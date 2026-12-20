"""
renderer.py - Draws ONE game world (the vault and everything in it).

The renderer only READS the game; it never changes a rule, a position or a
timer.  The game is still a flat grid of 28 x 16 tiles.  What changed is the
point of view: the grid is shown as an ISOMETRIC world (see gui/iso.py).

    projection      every grid position is turned into a pixel by iso.project();
                    nothing else knows the picture is not a flat board
    volume          walls, doors, racks and crates are solid boxes with a top
                    and two visible sides; characters stand on the floor
    depth           everything is drawn from the back of the room to the front
                    (in order of x + y), so a guard can walk behind a wall
    see-through     walls are cut low, and whoever is hidden behind one is
                    still shown faintly, so the thief is never lost
    lighting        the vault is dark; torches, cameras, loot and the thief
                    carry light, and walls stop it (rays are traced on the
                    grid, then projected)

The map is first drawn full size, then scaled into whatever rectangle a screen
asks for, so the same code draws a large map or one of the four race maps:

    renderer = Renderer(game)
    renderer.update(dt)                      # animations, once per frame
    renderer.draw_view(screen, some_rect)    # draw it there
"""

import math

import pygame

from environment.security import GUARD_VIEW_RANGE, CAMERA_VIEW_RANGE
from environment.vault import (
    DOOR, LOCKED_DOOR, OPEN_DOOR,
    ITEM_KEY, ITEM_GOLD, ITEM_GEM, ITEM_ENERGY,
)
from environment.game import (
    ALERT_CALM, ALERT_SUSPICIOUS, ALERT_ALARM, REQUIRED_LOOT, DOOR_LOCK_TICKS,
    EVENT_KEY_COLLECTED, EVENT_DOOR_UNLOCKED, EVENT_DOOR_LOCKED,
    EVENT_LOOT_COLLECTED, EVENT_ENERGY_COLLECTED, EVENT_ENTERED_RESTRICTED,
    EVENT_SPOTTED_BY_CAMERA, EVENT_SPOTTED_BY_GUARD, EVENT_NEED_LOOT,
    EVENT_ESCAPED, EVENT_CAUGHT, EVENT_EXHAUSTED, EVENT_TIMEOUT,
)
from gui import fx, iso, sprites
from gui.theme import COLORS, get_font, draw_text, mix_colors

# ---------------------------------------------------------------------------
# Sizes of the full-size map picture
# ---------------------------------------------------------------------------
TILE_SIZE = 40                  # the size of an icon in the legend and of marks on a tile
MAP_COLUMNS = 28
MAP_ROWS = 16
MAP_WIDTH = MAP_COLUMNS * TILE_SIZE            # 1120
MAP_HEIGHT = MAP_ROWS * TILE_SIZE              # 640
WALL_FACE = 14                  # (flat legend icons only)

PATH_COLOR = COLORS["accent"]
NOTHING = (255, 0, 255)

# Light
LIGHT_SCALE = 4                 # the light map is drawn 1/4 size, which blurs it nicely
LIGHT_RAY_COUNT = 48            # more rays = smoother cone edge
GUARD_LIGHT_COLOR = (255, 226, 160)
CAMERA_LIGHT_COLOR = (110, 215, 255)
DANGER_LIGHT_COLOR = (255, 70, 60)
LIGHT_REACH = iso.HALF_W * math.sqrt(2)        # map pixels (sideways) one tile of light covers

DOOR_SLIDE_TIME = 0.45          # seconds a vault door takes to slide open or shut
TOAST_TIME = 2.6
PULSE_TIME = 0.6
FLOAT_TIME = 1.2

ITEM_SPRITES = {ITEM_KEY: "key", ITEM_GOLD: "gold", ITEM_GEM: "gem", ITEM_ENERGY: "energy"}
ITEM_COLORS = {ITEM_KEY: COLORS["gold"], ITEM_GOLD: COLORS["gold"],
               ITEM_GEM: COLORS["purple"], ITEM_ENERGY: COLORS["green"]}
ITEM_LIGHTS = {ITEM_KEY: (150, 116, 40), ITEM_GOLD: (150, 116, 40),
               ITEM_GEM: (104, 84, 170), ITEM_ENERGY: (40, 130, 96)}


def facing_to_angle(facing):
    """Turn a direction like (1, 0) into an angle in radians."""
    return math.atan2(facing[1], facing[0])


# ===========================================================================
# Icon drawing functions
# Each draws one object centred on (cx, cy) with the given tile 'size'.
# They are also used by the "How to play" legend and the side panels.
# ===========================================================================
def _blit_centered(surface, picture, cx, cy):
    surface.blit(picture, picture.get_rect(center=(int(cx), int(cy))))


def draw_thief(surface, cx, cy, size, facing=(0, 1), carrying=False, frame=0):
    picture = sprites.character_icon("thief", int(size * 1.6), facing=facing,
                                     frame=frame, carrying=carrying)
    _blit_centered(surface, picture, cx, cy - size * 0.18)


def draw_guard(surface, cx, cy, size, facing=(0, 1), chasing=False, frame=0):
    picture = sprites.character_icon("guard", int(size * 1.6), facing=facing,
                                     frame=frame, chasing=chasing)
    _blit_centered(surface, picture, cx, cy - size * 0.18)


def draw_camera(surface, cx, cy, size, facing=(0, 1), alert=False, blink=True):
    picture = sprites.camera(facing_to_angle(facing), alert)
    if size != TILE_SIZE:
        picture = pygame.transform.smoothscale(picture, (size, size))
    _blit_centered(surface, picture, cx, cy)
    if blink:
        pygame.draw.circle(surface, COLORS["red"], (int(cx - size * 0.2), int(cy - size * 0.2)), 2)


def draw_key(surface, cx, cy, size):
    _blit_centered(surface, sprites.item("key", int(size)), cx, cy)


def draw_gold(surface, cx, cy, size):
    _blit_centered(surface, sprites.item("gold", int(size)), cx, cy)


def draw_gem(surface, cx, cy, size):
    _blit_centered(surface, sprites.item("gem", int(size)), cx, cy)


def draw_energy_cell(surface, cx, cy, size):
    _blit_centered(surface, sprites.item("energy", int(size)), cx, cy)


def draw_padlock(surface, cx, cy, size):
    _blit_centered(surface, sprites.item("padlock", int(size)), cx, cy)


def draw_door(surface, rect, horizontal_bar, state, time=0.0, lock_ratio=None, closed=None):
    """
    Draw a door filling a wall gap.
    horizontal_bar=True means the door sits in a horizontal wall.
    state is DOOR, LOCKED_DOOR or OPEN_DOOR.
    lock_ratio (0..1) is how much of a security lock's time is left, if any.
    closed (0..1) is how far the two halves are shut while the door is sliding;
    None means fully shut when locked and fully open otherwise.
    """
    rect = pygame.Rect(rect)
    if state == DOOR:
        _draw_doorway(surface, rect, horizontal_bar)
        return
    locked = state == LOCKED_DOOR
    if closed is None:
        closed = 1.0 if locked else 0.0
    sliding = 0.0 < closed < 1.0
    top = (150, 58, 66) if locked else (52, 104, 92)
    light = (232, 120, 120) if locked else (130, 226, 190)
    face = (84, 30, 38) if locked else (28, 62, 56)
    lamp = COLORS["red"] if locked else COLORS["green"]
    if horizontal_bar:                                      # two halves meet in the middle
        half = int(7 + (rect.width / 2 - 7) * closed)
        slabs = [pygame.Rect(rect.x, rect.y + 8, half, 16),
                 pygame.Rect(rect.right - half, rect.y + 8, half, 16)]
    else:
        length = rect.height - 10
        upper = int(9 + (length / 2 - 9) * closed)
        lower = int(7 + (length / 2 - 7) * closed)
        slabs = [pygame.Rect(rect.centerx - 8, rect.y, 16, upper),
                 pygame.Rect(rect.centerx - 8, rect.y + length - lower, 16, lower)]
    if closed >= 1.0:
        slabs = [slabs[0].union(slabs[1])]
    for slab in slabs:
        front = pygame.Rect(slab.x, slab.bottom, slab.width, 10)
        pygame.draw.rect(surface, face, front)
        pygame.draw.rect(surface, top, slab)
        pygame.draw.line(surface, light, slab.topleft, (slab.right - 1, slab.y))
        pygame.draw.line(surface, (20, 10, 14) if locked else (10, 24, 22),
                         (front.x, front.bottom - 1), (front.right - 1, front.bottom - 1))
    if locked and not sliding:
        slab = slabs[0]
        step = 8                                             # warning chevrons on the top
        old_clip = surface.get_clip()
        surface.set_clip(slab.clip(old_clip) if old_clip else slab)
        for offset in range(-slab.height, slab.width + slab.height, step * 2):
            pygame.draw.line(surface, (196, 84, 90), (slab.x + offset, slab.bottom),
                             (slab.x + offset + slab.height, slab.y), 3)
        surface.set_clip(old_clip)
        beat = 0.6 + 0.4 * math.sin(time * 5)
        fx.blit_glow(surface, slab.center, 13, lamp, int(150 * beat))
        draw_padlock(surface, slab.centerx, slab.centery, 22)
        if lock_ratio is not None:                           # security lock: time left
            arc = pygame.Rect(0, 0, 30, 30)
            arc.center = slab.center
            pygame.draw.arc(surface, (255, 220, 120), arc, math.pi / 2,
                            math.pi / 2 + math.tau * max(0.02, lock_ratio), 3)
    elif not locked and not sliding:
        strip = (rect.inflate(-18, -30) if horizontal_bar else rect.inflate(-30, -18))
        fx.blit_glow(surface, rect.center, 16, lamp, 70)
        pygame.draw.rect(surface, (40, 150, 116), strip, border_radius=2)
    else:
        fx.blit_glow(surface, rect.center, 18, lamp, 120)     # light spills while it moves


def _draw_doorway(surface, rect, horizontal_bar):
    """An ordinary doorway: always open, shown as a marked threshold on the floor."""
    plate = (40, 50, 80)
    edge = (104, 122, 164)
    if horizontal_bar:
        strip = pygame.Rect(rect.x + 2, rect.y + 12, rect.width - 4, 16)
        pygame.draw.rect(surface, plate, strip, border_radius=2)
        pygame.draw.line(surface, edge, (strip.x + 4, strip.y + 3), (strip.right - 5, strip.y + 3))
        pygame.draw.line(surface, edge, (strip.x + 4, strip.bottom - 4), (strip.right - 5, strip.bottom - 4))
        studs = [(strip.x + 3, strip.centery), (strip.right - 4, strip.centery)]
    else:
        strip = pygame.Rect(rect.x + 12, rect.y + WALL_FACE, 16, rect.height - WALL_FACE - 2)
        pygame.draw.rect(surface, plate, strip, border_radius=2)
        pygame.draw.line(surface, edge, (strip.x + 3, strip.y + 4), (strip.x + 3, strip.bottom - 5))
        pygame.draw.line(surface, edge, (strip.right - 4, strip.y + 4), (strip.right - 4, strip.bottom - 5))
        studs = [(strip.centerx, strip.y + 3), (strip.centerx, strip.bottom - 4)]
    for stud in studs:
        pygame.draw.circle(surface, (214, 170, 84), stud, 2)


def draw_exit(surface, rect, active, pulse, time=0.0):
    rect = pygame.Rect(rect)
    base = COLORS["green"] if active else (70, 110, 98)
    pad = rect.inflate(-6, -6)
    pygame.draw.rect(surface, (18, 60, 50) if active else (26, 44, 44), pad, border_radius=5)
    pygame.draw.rect(surface, base, pad, 2, border_radius=5)
    if active:
        fx.blit_glow(surface, rect.center, 30, base, int(60 + 60 * pulse))
    # three arrows marching out of the building
    travel = (time * 22) % 10 if active else 0
    for index in range(3):
        cx = rect.x + 9 + index * 9 + travel * 0.5
        shade = mix_colors((18, 60, 50), base, (index + 1) / 3 if active else 0.5)
        pygame.draw.lines(surface, shade, False,
                          [(cx, rect.centery - 6), (cx + 5, rect.centery), (cx, rect.centery + 6)], 3)
    draw_text(surface, "EXIT", get_font(9, True), base, (rect.centerx, rect.bottom - 4), "midbottom")


# ===========================================================================
# The Renderer
# ===========================================================================
class Renderer:
    """Draws the game world."""

    def __init__(self, game):
        self.map_surface = pygame.Surface((MAP_WIDTH, MAP_HEIGHT))
        self._lightmap = pygame.Surface((MAP_WIDTH // LIGHT_SCALE, MAP_HEIGHT // LIGHT_SCALE))
        self._lightmap_full = pygame.Surface((MAP_WIDTH, MAP_HEIGHT))
        self._scaled = {}               # view size -> a picture to scale the map into
        self.time = 0.0
        self.tick_seconds = 0.12        # how long one game tick lasts on screen
        self.path_color = PATH_COLOR
        self._light_cache = {}          # last drawn cone for each light
        self._view_scale = 0.75
        self.set_game(game)

    def set_game(self, game):
        """Point the renderer at a (new) game, e.g. after a restart."""
        self.game = game
        vault = game.vault
        self.theme = iso.theme_index(vault.seed)
        self.colors = iso.THEMES[self.theme]
        self.theme_name = self.colors["name"]
        self._sight_grid_doors = None
        self._door_tiles = self._find_door_tiles()
        self._heights, self._kinds = self._measure_walls()
        self._lamps = []                # [(grid x, grid y, colour)] lights fixed to walls
        self._scenery = self._build_scenery()
        self.static_layer = self._build_floor()
        self._base_light = self._build_base_light()
        self.toasts = []            # [text, color, age]
        self.pulses = []            # expanding rings [x, y, color, age]
        self.floaters = []          # rising text [text, color, x, y, age]
        self.bursts = []            # short flashes of light [x, y, color, age]
        self.particles = fx.Particles()
        self.shake = fx.Shake()
        self.flash_alpha = 0.0
        self.flash_color = COLORS["red"]
        self.visual_positions = {}
        self.visual_angles = {}
        self.light_tones = {}       # 0 = calm colour, 1 = danger colour
        self.show_debug_tiles = False
        self.path_tiles = []        # a planned path to draw (list of tiles)
        self.explored_tiles = set() # tiles a search has expanded
        self.frontier_tiles = set() # tiles a search is waiting to expand
        self._light_cache = {}
        self._motion = {}
        self._walk = {}             # name -> walk-cycle position
        self._trail = []            # where the thief has just been [x, y, age]
        self._alarm_mix = 0.0       # 0 = calm lighting, 1 = alarm lighting
        self._door_closed = {}      # door tile -> how far shut it is drawn (0 open .. 1 shut)
        self._queue = []            # things to draw this frame, sorted by depth
        self._cone_marks = []       # the outlines of the light cones, drawn on the floor
        self._ghosts = []           # pictures to show faintly through walls
        self._loot_value = game.thief.loot_value
        self.snap_visuals()

    # ------------------------------------------------------------------
    # Reading the building.  All of this is worked out once per vault.
    # ------------------------------------------------------------------
    def _solid(self, x, y):
        """Is there a wall tile here?  (Outside the map counts as empty.)"""
        vault = self.game.vault
        return vault.in_bounds(x, y) and vault.is_wall(x, y)

    def _find_door_tiles(self):
        vault = self.game.vault
        return [(x, y) for y in range(vault.height) for x in range(vault.width)
                if vault.tile_at(x, y) in (DOOR, LOCKED_DOOR, OPEN_DOOR)]

    def _measure_walls(self):
        """
        How tall each wall tile is drawn, and what it is shown as.

        The outer walls at the back are tall, the ones at the front are cut
        low so they hide nothing.  A group of wall tiles that touches no outer
        wall stands alone in a room: it is shown as furniture ("prop").  To the
        game every one of them is simply a wall.
        """
        vault = self.game.vault
        walls = {(x, y) for y in range(vault.height) for x in range(vault.width)
                 if vault.is_wall(x, y)}
        links = walls | set(self._door_tiles)    # a doorway joins the two walls beside it
        joined = set()                  # tiles connected to the outer walls
        frontier = [tile for tile in walls
                    if tile[0] in (0, vault.width - 1) or tile[1] in (0, vault.height - 1)]
        joined.update(frontier)
        while frontier:
            x, y = frontier.pop()
            for neighbour in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if neighbour in links and neighbour not in joined:
                    joined.add(neighbour)
                    frontier.append(neighbour)
        heights, kinds = {}, {}
        for x, y in walls:
            if (x, y) not in joined:
                kinds[(x, y)] = "prop"
                heights[(x, y)] = 14            # low enough that its neighbours show their sides
            elif x == 0 or y == 0:
                kinds[(x, y)] = "far"
                heights[(x, y)] = iso.HEIGHT_FAR
            elif x == vault.width - 1 or y == vault.height - 1:
                kinds[(x, y)] = "near"
                heights[(x, y)] = iso.HEIGHT_NEAR
            else:
                kinds[(x, y)] = "wall"
                heights[(x, y)] = iso.HEIGHT_WALL
        return heights, kinds

    @staticmethod
    def _tile_noise(x, y):
        """A fixed pseudo-random number 0..255 for a tile (same every time)."""
        return ((x * 73856093) ^ (y * 19349663) ^ 0x5bd1e995) >> 3 & 255

    def _build_scenery(self):
        """
        Every wall and piece of furniture as a picture with a depth, sorted
        from the back of the building to the front.
        Entries: (depth, order, picture, second picture or None, position).
        """
        vault = self.game.vault
        heights = self._heights
        beside_vault_door = set()
        for x, y in self._door_tiles:
            if vault.tile_at(x, y) in (LOCKED_DOOR, OPEN_DOOR):
                beside_vault_door.update(((x - 1, y), (x, y - 1)))
        scenery = []
        for (x, y), kind in self._kinds.items():
            noise = self._tile_noise(x, y)
            if kind == "prop":
                everything = (True, True, True, True)
                first = iso.prop_sprite(self.theme, everything, noise, False)
                second = iso.prop_sprite(self.theme, everything, noise, True)
                scenery.append((iso.depth_of(x, y) + 1.0, len(scenery), first.surface,
                                second.surface if second is not first else None,
                                first.position(x, y)))
                continue
            height = heights[(x, y)]
            lower_south = heights.get((x, y + 1), 0) < height
            lower_east = heights.get((x + 1, y), 0) < height
            sides = (heights.get((x, y - 1), 0) != height, lower_south,
                     heights.get((x - 1, y), 0) != height, lower_east)
            south_floor = lower_south and not self._solid(x, y + 1) and vault.in_bounds(x, y + 1)
            east_floor = lower_east and not self._solid(x + 1, y) and vault.in_bounds(x + 1, y)
            feature = None
            if kind != "near" and (south_floor or east_floor):
                if (x, y) in beside_vault_door:
                    feature = "terminal"
                elif noise % 7 == 0:
                    feature = "lamp"
                    lit = (x + 0.5, y + 1.4) if south_floor else (x + 1.4, y + 0.5)
                    self._lamps.append((lit[0], lit[1], self.colors["lamp"]))
                elif noise % 5 == 0:
                    feature = "stripe"
            sprite = iso.wall_sprite(self.theme, height, sides, noise % 6, feature)
            scenery.append((iso.depth_of(x, y) + 1.0, len(scenery), sprite.surface, None,
                            sprite.position(x, y)))
        scenery.sort()
        return scenery

    def _build_floor(self):
        """The floor of the whole vault as one picture (painted once)."""
        vault = self.game.vault
        colors = self.colors
        layer = pygame.Surface(self.map_surface.get_size())
        self._paint_surroundings(layer, vault)
        shadows = pygame.Surface(layer.get_size(), pygame.SRCALPHA)
        for y in range(vault.height):
            for x in range(vault.width):
                corners = iso.diamond(x, y)
                if vault.is_wall(x, y):
                    pygame.draw.polygon(layer, (14, 18, 30), corners)
                    continue
                restricted = vault.is_restricted(x, y)
                pair = colors["restricted"] if restricted else colors["floor"]
                seam = colors["restricted_seam"] if restricted else colors["seam"]
                noise = self._tile_noise(x, y)
                shade = (noise % 7) - 3
                base = tuple(max(0, c + shade) for c in pair[(x + y) % 2])
                pygame.draw.polygon(layer, base, corners)
                pygame.draw.polygon(layer, seam, corners, 1)
                pygame.draw.line(layer, tuple(min(255, c + 16) for c in base),
                                 iso.project(x + 0.06, y + 0.06), iso.project(x + 0.94, y + 0.06))
                if restricted:
                    for step in (0.3, 0.7):                      # faint warning stripes
                        pygame.draw.line(layer, seam, iso.project(x + step, y + 0.08),
                                         iso.project(x + 0.08, y + step))
                elif noise % 19 == 0:                            # a floor grate
                    pygame.draw.polygon(layer, tuple(max(0, c - 34) for c in base),
                                        iso.diamond(x, y, 0, 0.28))
                    pygame.draw.polygon(layer, seam, iso.diamond(x, y, 0, 0.28), 1)
                if vault.tile_at(x, y) == DOOR:                  # the threshold of a doorway
                    pygame.draw.polygon(layer, tuple(min(255, c + 22) for c in base),
                                        iso.diamond(x, y, 0, 0.2))
                # shadows the walls throw onto this tile
                west = self._heights.get((x - 1, y), 0)
                north = self._heights.get((x, y - 1), 0)
                if west:
                    reach = min(0.75, 0.2 + west / 60.0)
                    pygame.draw.polygon(shadows, (0, 0, 0, 96), [
                        iso.project(x, y), iso.project(x + reach, y),
                        iso.project(x + reach, y + 1), iso.project(x, y + 1)])
                if north:
                    reach = min(0.6, 0.14 + north / 90.0)
                    pygame.draw.polygon(shadows, (0, 0, 0, 62), [
                        iso.project(x, y), iso.project(x + 1, y),
                        iso.project(x + 1, y + reach), iso.project(x, y + reach)])
        layer.blit(fx.soften(shadows, 3), (0, 0))
        self._add_trip_lines(layer, vault)
        return layer

    def _paint_surroundings(self, layer, vault):
        """
        What the building stands on: a dark table with a faint grid, and a
        thick slab under the floor, so the vault reads as a solid model.
        (Colours are bright here because the light map darkens them later.)
        """
        size = layer.get_size()
        layer.blit(fx.vertical_gradient(size, (34, 44, 78), (12, 16, 30)), (0, 0))
        grid = (52, 68, 112)
        for index in range(-24, vault.width + 25, 2):             # the table's grid
            pygame.draw.line(layer, grid, iso.project(index, -24), iso.project(index, 44))
            pygame.draw.line(layer, grid, iso.project(-24, index), iso.project(52, index))
        width, height, slab = vault.width, vault.height, 18
        left, bottom, right = iso.project(0, height), iso.project(width, height), iso.project(width, 0)
        glow = pygame.Surface(size, pygame.SRCALPHA)               # light spilling from under it
        pygame.draw.polygon(glow, self.colors["trim"] + (70,), [
            iso.project(-1.2, -1.2), iso.project(width + 1.2, -1.2),
            iso.project(width + 1.2, height + 1.2), iso.project(-1.2, height + 1.2)])
        layer.blit(fx.soften(glow, 10), (0, slab))
        pygame.draw.polygon(layer, (56, 66, 100), [left, bottom, (bottom[0], bottom[1] + slab),
                                                   (left[0], left[1] + slab)])
        pygame.draw.polygon(layer, (34, 42, 70), [bottom, right, (right[0], right[1] + slab),
                                                  (bottom[0], bottom[1] + slab)])
        pygame.draw.line(layer, self.colors["trim"], (left[0], left[1] + slab - 3),
                         (bottom[0], bottom[1] + slab - 3))
        pygame.draw.line(layer, mix_colors(self.colors["trim"], (0, 0, 0), 0.4),
                         (bottom[0], bottom[1] + slab - 3), (right[0], right[1] + slab - 3))

    def _add_trip_lines(self, layer, vault):
        """A red laser line on the floor where a restricted zone begins."""
        for y in range(vault.height):
            for x in range(vault.width):
                if vault.is_wall(x, y) or not vault.is_restricted(x, y):
                    continue
                edges = (((x, y - 1), (x, y), (x + 1, y)), ((x, y + 1), (x, y + 1), (x + 1, y + 1)),
                         ((x - 1, y), (x, y), (x, y + 1)), ((x + 1, y), (x + 1, y), (x + 1, y + 1)))
                for (nx, ny), start, end in edges:
                    if (not vault.in_bounds(nx, ny) or vault.is_wall(nx, ny)
                            or vault.is_restricted(nx, ny)):
                        continue
                    a, b = iso.project(*start), iso.project(*end)
                    pygame.draw.line(layer, (120, 30, 36), a, b, 3)
                    pygame.draw.line(layer, (255, 110, 100), a, b, 1)
                    for point in (a, b):                         # the emitters
                        pygame.draw.circle(layer, (255, 190, 170), (int(point[0]), int(point[1])), 2)

    def _build_base_light(self):
        """The light that never changes: the dim room and the lamps on the walls."""
        base = pygame.Surface(self._lightmap.get_size())
        base.fill(self.colors["ambient"])
        for x, y, color in self._lamps:
            self._add_light((x, y), 2.3, tuple(int(c * 0.5) for c in color), base)
        return base

    # ------------------------------------------------------------------
    # Smooth movement: sprites walk toward their real tile position
    # ------------------------------------------------------------------
    def snap_visuals(self):
        """Put every sprite and light exactly where it belongs (no gliding)."""
        self.visual_positions = {}
        self.visual_angles = {}
        self.light_tones = {}
        self._motion = {}
        self._walk = {}
        self.visual_positions["thief"] = self._as_float(self.game.thief.position)
        for index, guard in enumerate(self.game.security.guards):
            self.visual_positions[("guard", index)] = self._as_float(guard.position)
            self.visual_angles[("guard", index)] = facing_to_angle(guard.facing)
            self.light_tones[("guard", index)] = 0.0
        for index, camera in enumerate(self.game.security.cameras):
            self.visual_angles[("camera", index)] = facing_to_angle(camera.facing)
            self.light_tones[("camera", index)] = 0.0

    @staticmethod
    def _as_float(tile):
        return [float(tile[0]), float(tile[1])]

    def _glide(self, name, tile, slowest, dt):
        """
        Walk a sprite to its tile at a steady pace.  The walk takes as long as
        the game takes between moves (up to 'slowest' ticks), so a character
        keeps moving instead of jumping and waiting.  This is only how it is
        shown: the game position has already changed.
        """
        position = self.visual_positions.setdefault(name, self._as_float(tile))
        motion = self._motion.get(name)
        if motion is None:
            motion = self._motion[name] = {"target": tuple(tile), "start": list(position),
                                           "t": 1.0, "length": self.tick_seconds, "since": 9.0}
        motion["since"] += dt
        if tuple(tile) != motion["target"]:
            jump = abs(tile[0] - position[0]) + abs(tile[1] - position[1])
            if jump > 3:                                         # e.g. a restart: no walking
                position[0], position[1] = float(tile[0]), float(tile[1])
                motion.update(target=tuple(tile), start=list(position), t=1.0, since=0.0)
                return
            longest = self.tick_seconds * slowest
            motion["length"] = max(0.06, min(motion["since"], longest))
            motion.update(target=tuple(tile), start=list(position), t=0.0, since=0.0)
        if motion["t"] < 1.0:
            motion["t"] = min(1.0, motion["t"] + dt / motion["length"])
            before = (position[0], position[1])
            position[0] = fx.lerp(motion["start"][0], motion["target"][0], motion["t"])
            position[1] = fx.lerp(motion["start"][1], motion["target"][1], motion["t"])
            moved = abs(position[0] - before[0]) + abs(position[1] - before[1])
            self._walk[name] = self._walk.get(name, 0.0) + moved * 2.0
        else:
            self._walk[name] = 0.0                               # standing still

    def _frame(self, name):
        """Which of the four walking pictures to show."""
        return int(self._walk.get(name, 0.0) * 4) % 4

    def _turn(self, name, facing, sharpness, dt):
        """Rotate a drawn angle smoothly toward the real facing direction."""
        target = facing_to_angle(facing)
        current = self.visual_angles.setdefault(name, target)
        difference = (target - current + math.pi) % (2 * math.pi) - math.pi
        self.visual_angles[name] = current + difference * (1 - math.exp(-sharpness * dt))

    def _fade_tone(self, name, target, dt):
        """Slowly shift a light between its calm colour (0) and danger colour (1)."""
        current = self.light_tones.get(name, 0.0)
        self.light_tones[name] = current + (target - current) * (1 - math.exp(-9 * dt))

    def update(self, dt):
        """Advance animations. Call once per frame with the frame time."""
        self.time += dt
        game = self.game
        before = tuple(self.visual_positions.get("thief", (0, 0)))
        self._glide("thief", game.thief.position, 1.05, dt)
        after = self.visual_positions["thief"]
        if math.hypot(after[0] - before[0], after[1] - before[1]) > 0.001:
            if not self._trail or math.hypot(after[0] - self._trail[-1][0],
                                             after[1] - self._trail[-1][1]) > 0.45:
                self._trail.append([after[0], after[1], 0.0])

        thief_tile = game.thief.position
        for index, guard in enumerate(game.security.guards):
            name = ("guard", index)
            self._glide(name, guard.position, 3.1, dt)
            self._turn(name, guard.facing, 9.0, dt)
            danger = 1.0 if (guard.mode == "chase" or thief_tile in guard.visible_tiles) else 0.0
            self._fade_tone(name, danger, dt)
        for index, camera in enumerate(game.security.cameras):
            name = ("camera", index)
            self._turn(name, camera.facing, 7.0, dt)
            self._fade_tone(name, 1.0 if thief_tile in camera.visible_tiles else 0.0, dt)

        for group, limit in ((self.toasts, TOAST_TIME), (self.pulses, PULSE_TIME),
                             (self.floaters, FLOAT_TIME), (self.bursts, 0.5), (self._trail, 1.4)):
            for entry in group:
                entry[-1] += dt
            group[:] = [entry for entry in group if entry[-1] < limit]

        self._slide_doors(dt)
        self.particles.update(dt)
        self.shake.update(dt)
        self._alarm_mix = fx.approach(self._alarm_mix, game.alert_level / 2.0, 4.0, dt)
        self.flash_alpha = max(0.0, self.flash_alpha - dt * 220)

    def _slide_doors(self, dt):
        """Vault doors slide open and shut instead of jumping (only how they look)."""
        vault = self.game.vault
        for tile in self._door_tiles:
            state = vault.tile_at(*tile)
            if state == DOOR:
                continue
            target = 1.0 if state == LOCKED_DOOR else 0.0
            current = self._door_closed.get(tile, target)
            if current != target:
                step = dt / DOOR_SLIDE_TIME
                current = min(target, current + step) if target > current \
                    else max(target, current - step)
            self._door_closed[tile] = current

    # ------------------------------------------------------------------
    # Reacting to game events (messages and effects)
    # ------------------------------------------------------------------
    def handle_events(self, events):
        thief_tile = self.game.thief.position
        for event in events:
            if event == EVENT_KEY_COLLECTED:
                self._toast("Key collected", COLORS["gold"])
                self._celebrate(thief_tile, COLORS["gold"], "KEY")
            elif event == EVENT_DOOR_UNLOCKED:
                self._toast("Vault door unlocked", COLORS["green"])
                door = self._find_open_door()
                self._celebrate(door or thief_tile, COLORS["green"], "UNLOCKED")
                self.shake.add(0.25)
            elif event == EVENT_DOOR_LOCKED:
                self._toast("Locked - you need the key", COLORS["orange"])
                self.shake.add(0.18)
            elif event == EVENT_LOOT_COLLECTED:
                self._toast("Loot secured! Now escape", COLORS["gold"])
                gained = self.game.thief.loot_value - self._loot_value
                self._celebrate(thief_tile, COLORS["gold"],
                                "+$" + str(gained) if gained > 0 else "LOOT", 26)
            elif event == EVENT_ENERGY_COLLECTED:
                self._toast("Energy restored", COLORS["green"])
                self._celebrate(thief_tile, COLORS["green"], "ENERGY")
            elif event == EVENT_ENTERED_RESTRICTED:
                self._toast("Restricted area", COLORS["orange"])
            elif event == EVENT_SPOTTED_BY_CAMERA:
                self._toast("Spotted by camera!", COLORS["red"])
                self._flash(COLORS["red"])
                self.shake.add(0.35)
            elif event == EVENT_SPOTTED_BY_GUARD:
                self._toast("A guard has seen you!", COLORS["red"])
                self._flash(COLORS["red"])
                self.shake.add(0.45)
            elif event == EVENT_NEED_LOOT:
                self._toast("Steal the loot before leaving", COLORS["orange"])
            elif event in (EVENT_ESCAPED, EVENT_CAUGHT, EVENT_EXHAUSTED, EVENT_TIMEOUT):
                won = event == EVENT_ESCAPED
                self._flash(COLORS["green"] if won else COLORS["red"])
                self._celebrate(thief_tile, COLORS["green"] if won else COLORS["red"], "", 34)
                self.shake.add(0.3 if won else 0.8)
        self._loot_value = self.game.thief.loot_value

    def _find_open_door(self):
        vault = self.game.vault
        for x, y in self._door_tiles:
            if vault.tile_at(x, y) == OPEN_DOOR:
                return (x, y)
        return None

    def _toast(self, text, color):
        for toast in self.toasts:
            if toast[0] == text and toast[2] < 1.5:
                return                          # already showing this message
        self.toasts.append([text, color, 0.0])
        self.toasts = self.toasts[-3:]          # keep at most 3 messages

    def _pulse(self, tile, color):
        self.pulses.append([tile[0], tile[1], color, 0.0])

    def _celebrate(self, tile, color, text="", sparks=16):
        """A ring, a flash of light, sparks and a small rising label on a tile."""
        self._pulse(tile, color)
        self.bursts.append([tile[0], tile[1], color, 0.0])
        self.particles.emit(iso.tile_center(tile[0], tile[1], 22), color, sparks, speed=150,
                            life=0.7, size=5, gravity=160)
        if text:
            self.floaters.append([text, color, tile[0], tile[1], 0.0])

    def announce(self, text, color, tile=None):
        """Show a message a screen wants on the map (e.g. security locked a door)."""
        self._toast(text, color)
        if tile is not None:
            self._pulse(tile, color)
            self.bursts.append([tile[0], tile[1], color, 0.0])
            self.shake.add(0.3)

    def _flash(self, color):
        self.flash_color = color
        self.flash_alpha = 120.0

    # ------------------------------------------------------------------
    # Drawing a whole frame
    # ------------------------------------------------------------------
    def draw_view(self, screen, rect, show_messages=True):
        """Draw the map scaled into 'rect' (keep the 28:16 shape)."""
        rect = pygame.Rect(rect)
        self._view_scale = rect.width / MAP_WIDTH
        self._draw_map()
        self._draw_flash(self.map_surface)
        scaled = self._scaled.get(rect.size)
        if scaled is None:
            scaled = self._scaled[rect.size] = pygame.Surface(rect.size)
        pygame.transform.smoothscale(self.map_surface, rect.size, scaled)
        offset = self.shake.offset(9.0 * self._view_scale)
        old_clip = screen.get_clip()
        screen.set_clip(rect.clip(old_clip) if old_clip else rect)
        screen.blit(scaled, (rect.x + offset[0], rect.y + offset[1]))
        screen.set_clip(old_clip)
        self._draw_alert_frame(screen, rect)
        if show_messages:
            self._draw_toasts(screen, rect)

    def _draw_map(self):
        surface = self.map_surface
        surface.blit(self.static_layer, (0, 0))
        self._draw_exit(surface)
        self._draw_lights(surface)              # the darkness, and the light in it
        # marks lying on the floor
        self._draw_trail(surface)
        self._draw_search(surface)
        self._draw_last_seen(surface)
        self._draw_thief_glow(surface)
        # everything that stands up, from the back of the building to the front
        self._queue = []
        self._ghosts = []
        self._queue_doors()
        self._queue_items()
        self._queue_cameras()
        self._queue_exit_sign()
        self._draw_guards(surface)
        self._draw_thief(surface)
        self._draw_in_depth_order(surface)
        self._draw_ghosts(surface)
        # effects in the air
        self._draw_alert_bubbles(surface)
        self._draw_pulses(surface)
        self.particles.draw(surface)
        self._draw_floaters(surface)

    def _tile_rect(self, x, y):
        """The smallest rectangle around the diamond of tile (x, y)."""
        left = iso.project(x, y + 1)[0]
        top = iso.project(x, y)[1]
        return pygame.Rect(int(left), int(top), iso.TILE_W, iso.TILE_H)

    def _pixel_center(self, x, y):
        """The middle of tile (x, y) on the map picture (x and y may be fractions)."""
        return iso.tile_center(x, y)

    def _detailed(self):
        """False on the small race maps, where small text would be unreadable."""
        return self._view_scale > 0.55

    def _later(self, depth, draw):
        """Ask for something to be drawn at this depth (see _draw_in_depth_order)."""
        self._queue.append((depth, 100000 + len(self._queue), draw, None, None))

    def _draw_in_depth_order(self, surface):
        """
        Far things first, near things last, so near things cover far ones.
        Walls and furniture are pictures; everything else is a small function.
        """
        blink = int(self.time * 1.6)
        for _depth, order, first, second, position in sorted(self._scenery + self._queue):
            if position is None:
                first(surface)
            elif second is not None and (blink + order) % 2:
                surface.blit(second, position)
            else:
                surface.blit(first, position)

    # ------------------------------------------------------------------
    # Marks on the floor
    # ------------------------------------------------------------------
    def _draw_search(self, surface):
        """Search results: expanded tiles, waiting tiles and the planned path."""
        if self.explored_tiles or self.frontier_tiles:
            shade = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
            for x, y in self.explored_tiles:
                pygame.draw.polygon(shade, (168, 140, 255, 96), iso.diamond(x, y, 0, 0.1))
            beat = 150 + int(90 * math.sin(self.time * 8))
            for x, y in self.frontier_tiles:
                pygame.draw.polygon(shade, (255, 158, 54, beat), iso.diamond(x, y, 0, 0.14), 3)
            surface.blit(shade, (0, 0))
        if len(self.path_tiles) > 1:
            points = [iso.tile_center(x, y) for x, y in self.path_tiles]
            color = self.path_color
            wide = 4 if self._detailed() else 8
            pygame.draw.lines(surface, mix_colors(color, (0, 0, 0), 0.55), False, points, wide + 5)
            pygame.draw.lines(surface, color, False, points, wide)
            pygame.draw.lines(surface, mix_colors(color, (255, 255, 255), 0.6), False, points,
                              max(1, wide // 3))
            # dots that run along the path show which way it goes
            total = len(points) - 1
            for index in range(0, total, 3):
                along = (index + (self.time * 6) % 3) % total
                whole = int(along)
                a, b = points[whole], points[min(total, whole + 1)]
                part = along - whole
                dot = (a[0] + (b[0] - a[0]) * part, a[1] + (b[1] - a[1]) * part)
                pygame.draw.circle(surface, (255, 255, 255), dot, wide // 2 + 1)
            end = self.path_tiles[-1]
            pygame.draw.polygon(surface, color, iso.diamond(end[0], end[1], 0, 0.12), 3)

    def _draw_exit(self, surface):
        """The exit: a lit pad on the floor (its sign is drawn with the scenery)."""
        x, y = self.game.vault.exit_pos
        active = self.game.thief.loot_count >= REQUIRED_LOOT
        base = COLORS["green"] if active else (70, 110, 98)
        pygame.draw.polygon(surface, mix_colors((20, 40, 40), base, 0.75 if active else 0.4),
                            iso.diamond(x, y, 0, 0.08))
        pygame.draw.polygon(surface, mix_colors(base, (255, 255, 255), 0.5),
                            iso.diamond(x, y, 0, 0.08), 2)
        if active:                                               # arrows running across the pad
            shift = (self.time * 1.4) % 0.3
            for step in (0.2, 0.5):
                a = iso.project(x + step + shift, y + 0.25)
                b = iso.project(x + step + shift + 0.12, y + 0.5)
                c = iso.project(x + step + shift, y + 0.75)
                pygame.draw.lines(surface, (230, 255, 240), False, [a, b, c], 2)

    def _queue_exit_sign(self):
        x, y = self.game.vault.exit_pos
        active = self.game.thief.loot_count >= REQUIRED_LOOT

        def draw(surface):
            color = COLORS["green"] if active else (90, 130, 118)
            bob = math.sin(self.time * 2.4) * 2 if active else 0
            cx, cy = iso.tile_center(x, y, 46 + bob)
            if active:
                fx.blit_glow(surface, (cx, cy), 30, color, 110)
            plate = pygame.Rect(0, 0, 44, 18)
            plate.center = (cx, cy)
            pygame.draw.rect(surface, (8, 26, 22), plate, border_radius=4)
            pygame.draw.rect(surface, color, plate, 2, border_radius=4)
            draw_text(surface, "EXIT", get_font(13, True), color, plate.center, "center")
            foot = iso.tile_center(x, y)
            pygame.draw.line(surface, mix_colors((8, 26, 22), color, 0.5), (cx, plate.bottom),
                             (foot[0], foot[1] - 4), 1)

        self._later(iso.depth_of(x, y) + 1.4, draw)

    def _draw_trail(self, surface):
        """Fading marks where the thief has just walked."""
        for x, y, age in self._trail:
            fade = 1 - age / 1.4
            cx, cy = iso.tile_center(x, y)
            mark = pygame.Rect(0, 0, int(4 + 8 * fade), int(2 + 4 * fade))
            mark.center = (cx, cy + 2)
            pygame.draw.ellipse(surface, mix_colors((20, 30, 46), COLORS["accent"], fade * 0.6), mark)

    def _draw_last_seen(self, surface):
        """A marker on the tile where security last saw the thief."""
        tile = self.game.last_known_pos
        if tile is None or self.game.alert_level == ALERT_CALM:
            return
        beat = (self.time * 1.6) % 1.0
        color = COLORS["red"] if self.game.alert_level == ALERT_ALARM else COLORS["orange"]
        ring = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
        grow = 0.5 * beat
        outer = [iso.project(tile[0] - grow, tile[1] - grow), iso.project(tile[0] + 1 + grow, tile[1] - grow),
                 iso.project(tile[0] + 1 + grow, tile[1] + 1 + grow),
                 iso.project(tile[0] - grow, tile[1] + 1 + grow)]
        pygame.draw.polygon(ring, color + (int(230 * (1 - beat)),), outer, 3)
        area = pygame.Rect(0, 0, 160, 90)
        area.center = iso.tile_center(*tile)
        area = area.clip(surface.get_rect())
        surface.blit(ring, area.topleft, area)
        pygame.draw.polygon(surface, color, iso.diamond(tile[0], tile[1], 0, 0.06), 2)
        if self._detailed():
            cx, cy = iso.tile_center(*tile)
            draw_text(surface, "LAST SEEN", get_font(13, True), color, (cx, cy - 16), "midbottom",
                      shadow=(0, 0, 0))

    def _draw_thief_glow(self, surface):
        """A cool pool of light under the thief so they stand out in the dark."""
        vx, vy = self.visual_positions["thief"]
        cx, cy = iso.tile_center(vx, vy)
        pool = fx.remember(("thief_pool",), lambda: pygame.transform.smoothscale(
            fx.glow(40, COLORS["accent"], 90), (88, 44)))
        surface.blit(pool, (cx - 44, cy - 20))

    def _draw_debug_tiles(self, surface):
        """Press F1 to see the exact tiles the game uses for detection."""
        debug = pygame.Surface(self.map_surface.get_size(), pygame.SRCALPHA)
        for camera in self.game.security.cameras:
            for x, y in camera.visible_tiles:
                pygame.draw.polygon(debug, (56, 214, 255, 150), iso.diamond(x, y, 0, 0.06), 2)
        for guard in self.game.security.guards:
            for x, y in guard.visible_tiles:
                pygame.draw.polygon(debug, (255, 200, 64, 170), iso.diamond(x, y, 0, 0.16), 2)
        surface.blit(debug, (0, 0))

    # ------------------------------------------------------------------
    # Light.  A small "light map" starts as the dim room, every light is added
    # to it, and the result is multiplied over the floor: places no light
    # reaches stay dark.  Cones are traced on the GRID with rays, so walls stop
    # them exactly where the game says, and only then projected.
    # ------------------------------------------------------------------
    def _draw_lights(self, surface):
        game = self.game
        lightmap = self._lightmap
        self._cone_marks = []
        lightmap.blit(self._base_light, (0, 0))
        if self._alarm_mix > 0.02:                                # the alarm reddens the room
            beat = 0.5 + 0.5 * math.sin(self.time * (9 if game.alert_level == ALERT_ALARM else 3))
            red = int(46 * self._alarm_mix * (0.5 + 0.5 * beat))
            lightmap.fill((red, red // 8, red // 6), special_flags=pygame.BLEND_RGB_ADD)

        for (x, y), kind in game.vault.items.items():
            if kind in ITEM_LIGHTS:
                self._add_light((x + 0.5, y + 0.5), 1.5, ITEM_LIGHTS[kind])
        vault = game.vault
        for x, y in self._door_tiles:
            tile = vault.tile_at(x, y)
            if tile == LOCKED_DOOR:
                self._add_light((x + 0.5, y + 0.5), 1.4, (150, 50, 50))
            elif tile == OPEN_DOOR:
                self._add_light((x + 0.5, y + 0.5), 1.4, (40, 120, 96))
        exit_active = game.thief.loot_count >= REQUIRED_LOOT
        ex, ey = vault.exit_pos
        self._add_light((ex + 0.5, ey + 0.5), 2.2 if exit_active else 1.4,
                        (56, 170, 124) if exit_active else (30, 80, 64))

        for index, camera in enumerate(game.security.cameras):
            name = ("camera", index)
            origin = (camera.x + 0.5, camera.y + 0.5)
            color = mix_colors(CAMERA_LIGHT_COLOR, DANGER_LIGHT_COLOR, self.light_tones[name])
            self._add_cone(name, origin, self.visual_angles[name], CAMERA_VIEW_RANGE, color, 0.95)
            self._add_light(origin, 1.1, mix_colors((0, 0, 0), color, 0.6))

        for index, _guard in enumerate(game.security.guards):
            name = ("guard", index)
            vx, vy = self.visual_positions[name]
            origin = (vx + 0.5, vy + 0.5)
            color = mix_colors(GUARD_LIGHT_COLOR, DANGER_LIGHT_COLOR, self.light_tones[name])
            self._add_cone(name, origin, self.visual_angles[name], GUARD_VIEW_RANGE, color, 0.9)
            self._add_light(origin, 1.4, mix_colors((0, 0, 0), color, 0.62))

        vx, vy = self.visual_positions["thief"]
        self._add_light((vx + 0.5, vy + 0.5), 2.9, (96, 140, 168))
        for x, y, color, age in self.bursts:                      # a pick-up flashes
            fade = 1 - age / 0.5
            self._add_light((x + 0.5, y + 0.5), 3.6, mix_colors((0, 0, 0), color, fade))

        pygame.transform.smoothscale(lightmap, self._lightmap_full.get_size(), self._lightmap_full)
        surface.blit(self._lightmap_full, (0, 0), special_flags=pygame.BLEND_RGB_MULT)
        for mark, position in self._cone_marks:                   # where guards and cameras see
            surface.blit(mark, position)
        if self.show_debug_tiles:
            self._draw_debug_tiles(surface)

    @staticmethod
    def _light_size(radius):
        """Half width and half height (light-map pixels) of a light 'radius' tiles wide."""
        half_width = max(3, int(radius * LIGHT_REACH / LIGHT_SCALE))
        return half_width, max(2, half_width // 2)

    @staticmethod
    def _light_picture(half_width, half_height, color):
        """
        A light for the light map: bright in the middle, black at the rim.  A
        round pool of light on the floor looks like a flat oval from this angle.
        """
        key = ("iso_light", half_width, half_height, tuple(c // 6 for c in color))

        def build():
            picture = pygame.Surface((half_width * 2, half_width * 2))
            for step in range(half_width):
                fade = (step / half_width) ** 1.5
                pygame.draw.circle(picture, tuple(int(c * fade) for c in color),
                                   (half_width, half_width), half_width - step)
            return pygame.transform.smoothscale(picture, (half_width * 2, half_height * 2))

        return fx.remember(key, build)

    def _add_light(self, position, radius, color, target=None):
        """Add a pool of light at a grid position (radius in tiles) to the light map."""
        half_width, half_height = self._light_size(radius)
        px, py = iso.project(position[0], position[1])
        (target or self._lightmap).blit(
            self._light_picture(half_width, half_height, color),
            (int(px / LIGHT_SCALE) - half_width, int(py / LIGHT_SCALE) - half_height),
            special_flags=pygame.BLEND_RGB_ADD)

    def _add_cone(self, name, origin, angle, view_range, color, strength):
        """
        Add one cone of light (90 degrees wide) to the light map.

        Building a cone is the most expensive part of drawing, so the result
        is remembered and reused until the light moves, turns or changes colour.
        """
        cache_key = (round(origin[0] * 12), round(origin[1] * 12), round(angle, 2),
                     tuple(c // 8 for c in color),
                     len(self.game.vault.locked_door_positions()))
        cached = self._light_cache.get(name)
        if cached is None or cached[0] != cache_key:
            cached = (cache_key,) + self._build_cone(origin, angle, view_range + 0.5, color, strength)
            self._light_cache[name] = cached
        half_width, half_height = self._light_size(view_range + 0.5)
        px, py = iso.project(origin[0], origin[1])
        self._lightmap.blit(cached[1], (int(px / LIGHT_SCALE) - half_width,
                                        int(py / LIGHT_SCALE) - half_height),
                            special_flags=pygame.BLEND_RGB_ADD)
        self._cone_marks.append((cached[2], cached[3]))

    def _build_cone(self, origin, angle, reach, color, strength):
        """Create the picture of a light cone (see _add_cone), at light-map size."""
        half_width, half_height = self._light_size(reach)
        px, py = iso.project(origin[0], origin[1])
        corner = (int(px / LIGHT_SCALE) - half_width, int(py / LIGHT_SCALE) - half_height)

        def place(grid):
            x, y = iso.project(grid[0], grid[1])
            return (x / LIGHT_SCALE - corner[0], y / LIGHT_SCALE - corner[1])

        half_angle = math.pi / 4
        points = [place(origin)]
        for i in range(LIGHT_RAY_COUNT + 1):
            ray_angle = angle - half_angle + (2 * half_angle) * i / LIGHT_RAY_COUNT
            points.append(place(self._trace_ray(origin, ray_angle, reach)))
        mask = pygame.Surface((half_width * 2, half_height * 2))
        pygame.draw.polygon(mask, (255, 255, 255), points)
        light = self._light_picture(half_width, half_height,
                                    tuple(int(c * strength) for c in color)).copy()
        light.blit(mask, (0, 0), special_flags=pygame.BLEND_RGB_MULT)
        # The same shape again as a faint coloured sheet on the floor with a
        # clear edge: this is what shows the player exactly where it is unsafe.
        size = (half_width * 2 * LIGHT_SCALE, half_height * 2 * LIGHT_SCALE)
        mark = pygame.Surface(size, pygame.SRCALPHA)
        outline = [(x * LIGHT_SCALE, y * LIGHT_SCALE) for x, y in points]
        pygame.draw.polygon(mark, (color[0], color[1], color[2], 44), outline)
        pygame.draw.lines(mark, (color[0], color[1], color[2], 170), True, outline, 2)
        return light, mark, (corner[0] * LIGHT_SCALE, corner[1] * LIGHT_SCALE)

    def _trace_ray(self, origin, angle, limit):
        """
        Follow a ray across the GRID, tile by tile, until it meets something
        that blocks sight.  'origin' and the result are grid positions (tiles,
        with fractions); 'limit' is the longest reach in tiles.  The light
        reaches a little way onto the tile it hits.
        """
        dx = math.cos(angle)
        dy = math.sin(angle)
        blocked = self._sight_grid()
        columns = len(blocked[0])
        rows = len(blocked)
        x, y = origin
        tile_x, tile_y = int(x), int(y)
        step_x = 1 if dx > 0 else -1
        step_y = 1 if dy > 0 else -1
        far = float("inf")
        delta_x = abs(1 / dx) if dx else far
        delta_y = abs(1 / dy) if dy else far
        next_x = ((tile_x + (dx > 0)) - x) / dx if dx else far
        next_y = ((tile_y + (dy > 0)) - y) / dy if dy else far
        travelled = 0.0
        while True:
            if next_x < next_y:
                travelled = next_x
                next_x += delta_x
                tile_x += step_x
            else:
                travelled = next_y
                next_y += delta_y
                tile_y += step_y
            if travelled >= limit:
                travelled = limit
                break
            if (tile_x < 0 or tile_y < 0 or tile_x >= columns or tile_y >= rows
                    or blocked[tile_y][tile_x]):
                travelled = min(limit, travelled + 0.05)
                break
        return (x + dx * travelled, y + dy * travelled)

    def _sight_grid(self):
        """
        A plain list-of-lists saying which tiles block light.  Looking this up
        is much faster than asking the vault thousands of times per frame.
        It is rebuilt only when a door is locked or unlocked.
        """
        vault = self.game.vault
        door_count = len(vault.locked_door_positions())
        if getattr(self, "_sight_grid_doors", None) != door_count:
            self._sight_grid_data = [
                [vault.blocks_sight(x, y) for x in range(vault.width)]
                for y in range(vault.height)
            ]
            self._sight_grid_doors = door_count
        return self._sight_grid_data

    # ------------------------------------------------------------------
    # Things that stand up.  Each one is queued with its depth.
    # ------------------------------------------------------------------
    def _queue_doors(self):
        vault = self.game.vault
        relocked = self.game.relocked_doors
        for x, y in self._door_tiles:
            state = vault.tile_at(x, y)
            # A door in a wall that runs along x has walls to its left and right.
            along_x = self._solid(x - 1, y) and self._solid(x + 1, y)
            if state == DOOR:
                self._queue_doorway(x, y, along_x)
                continue
            closed = self._door_closed.get((x, y), 1.0 if state == LOCKED_DOOR else 0.0)
            ratio = relocked[(x, y)] / float(DOOR_LOCK_TICKS) if (x, y) in relocked else None
            self._queue_vault_door(x, y, along_x, state == LOCKED_DOOR, closed, ratio)

    def _queue_doorway(self, x, y, along_x):
        """An ordinary doorway: two posts with a small light, always open."""
        top, left, right = (150, 166, 204), (92, 108, 148), (60, 72, 106)
        trim = self.colors["trim"]
        for start in (0.0, 0.86):
            box = (start, 0.34, start + 0.14, 0.66) if along_x else (0.34, start, 0.66, start + 0.14)

            def draw(surface, box=box):
                iso.box_at(surface, x, y, box[0], box[1], box[2], box[3], 0, iso.HEIGHT_DOOR,
                           top, left, right, (210, 222, 248))
                lamp = iso.project(x + (box[0] + box[2]) / 2, y + (box[1] + box[3]) / 2,
                                   iso.HEIGHT_DOOR + 2)
                pygame.draw.circle(surface, trim, (int(lamp[0]), int(lamp[1])), 2)

            self._later(iso.depth_of(x + (box[0] + box[2]) / 2, y + (box[1] + box[3]) / 2), draw)

    def _queue_vault_door(self, x, y, along_x, locked, closed, lock_ratio):
        """A heavy door in two halves that slide apart.  Red when locked, green when open."""
        if locked:
            top, left, right, edge = (206, 78, 86), (150, 48, 58), (100, 30, 40), (255, 150, 150)
            lamp = COLORS["red"]
        else:
            top, left, right, edge = (70, 150, 126), (40, 104, 90), (26, 70, 64), (150, 240, 200)
            lamp = COLORS["green"]
        half = 0.14 + (0.5 - 0.14) * closed              # how long each half is
        for index, (a, b) in enumerate(((0.0, half), (1.0 - half, 1.0))):
            box = (a, 0.33, b, 0.67) if along_x else (0.33, a, 0.67, b)

            def draw(surface, box=box):
                iso.box_at(surface, x, y, box[0], box[1], box[2], box[3], 0, iso.HEIGHT_DOOR,
                           top, left, right, edge)

            self._later(iso.depth_of(x + (box[0] + box[2]) / 2, y + (box[1] + box[3]) / 2), draw)

        def badge(surface):
            cx, cy = iso.tile_center(x, y, iso.HEIGHT_DOOR + 12)
            beat = 0.6 + 0.4 * math.sin(self.time * 5)
            fx.blit_glow(surface, (cx, cy), 16, lamp, int(150 * beat))
            if locked and closed >= 1.0:
                picture = sprites.item("padlock", 24)
                surface.blit(picture, picture.get_rect(center=(cx, cy)))
                if lock_ratio is not None:                       # security lock: time left
                    arc = pygame.Rect(0, 0, 32, 32)
                    arc.center = (cx, cy)
                    pygame.draw.arc(surface, (255, 220, 120), arc, math.pi / 2,
                                    math.pi / 2 + math.tau * max(0.02, lock_ratio), 3)
            else:
                pygame.draw.circle(surface, lamp, (cx, cy + 8), 3)

        self._later(iso.depth_of(x, y) + 1.45, badge)

    def _queue_items(self):
        for (x, y), kind in self.game.vault.items.items():
            name = ITEM_SPRITES.get(kind)
            if name is None:
                continue
            picture = sprites.item(name)
            color = ITEM_COLORS[kind]
            bob = math.sin(self.time * 3.0 + x * 0.9 + y * 1.7) * 2.5
            cx, cy = iso.tile_center(x, y)
            position = picture.get_rect(center=(cx, int(cy - 16 + bob))).topleft
            twinkle = math.sin(self.time * 4.0 + x * 2.3 + y * 1.1)

            def draw(surface, cx=cx, cy=cy, bob=bob, picture=picture, position=position,
                     color=color, twinkle=twinkle, kind=kind):
                shadow = pygame.Rect(0, 0, 24 - int(bob), 10)
                shadow.center = (cx, cy + 1)
                pygame.draw.ellipse(surface, (8, 10, 18), shadow)
                fx.blit_glow(surface, (cx, cy - 14), 26, color, 70)
                surface.blit(picture, position)
                if twinkle > 0.55 and kind != ITEM_ENERGY:       # a glint
                    size = int(3 + 7 * (twinkle - 0.55) / 0.45)
                    sx, sy = cx + 8, int(cy - 26 + bob)
                    pygame.draw.line(surface, (255, 255, 255), (sx - size, sy), (sx + size, sy), 2)
                    pygame.draw.line(surface, (255, 255, 255), (sx, sy - size), (sx, sy + size), 2)

            self._later(iso.depth_of(x, y) + 0.98, draw)
            self._ghosts.append((picture, position, 96))

    def _queue_cameras(self):
        alarm = self.game.alert_level == ALERT_ALARM
        blink = int(self.time * 2) % 2 == 0
        for index, camera in enumerate(self.game.security.cameras):
            angle = self.visual_angles[("camera", index)]
            seeing = self.light_tones[("camera", index)] > 0.5
            lens_color = COLORS["red"] if (alarm or seeing) else COLORS["accent"]

            def draw(surface, camera=camera, angle=angle, lens_color=lens_color):
                foot = iso.tile_center(camera.x, camera.y)
                head = iso.tile_center(camera.x, camera.y, 38)
                pygame.draw.ellipse(surface, (8, 10, 18), (foot[0] - 9, foot[1] - 4, 18, 9))
                pygame.draw.line(surface, (20, 26, 42), (foot[0] + 1, foot[1]), (head[0] + 1, head[1]), 4)
                pygame.draw.line(surface, (96, 112, 150), foot, head, 2)
                # where the lens points, turned from the grid into the picture
                dx, dy = math.cos(angle), math.sin(angle)
                sx, sy = (dx - dy) * iso.HALF_W, (dx + dy) * iso.HALF_H
                length = math.hypot(sx, sy) or 1.0
                lens = (head[0] + sx / length * 9, head[1] + sy / length * 6 + 1)
                behind = sy < 0                                  # looking away from us
                if behind:
                    pygame.draw.circle(surface, lens_color, (int(lens[0]), int(lens[1])), 3)
                pygame.draw.ellipse(surface, (40, 50, 78), (head[0] - 10, head[1] - 5, 20, 14))
                pygame.draw.ellipse(surface, (88, 104, 142), (head[0] - 10, head[1] - 7, 20, 13))
                pygame.draw.ellipse(surface, (140, 156, 194), (head[0] - 7, head[1] - 6, 10, 4))
                if not behind:
                    pygame.draw.circle(surface, (10, 13, 22), (int(lens[0]), int(lens[1])), 5)
                    pygame.draw.circle(surface, lens_color, (int(lens[0]), int(lens[1])), 3)
                fx.add_glow(surface, lens, 12, lens_color, 150)
                if blink:
                    surface.fill(COLORS["red"], (head[0] - 2, head[1] - 9, 3, 3))

            self._later(iso.depth_of(camera.x, camera.y) + 0.96, draw)

    def _queue_character(self, picture, vx, vy, extra_depth, ghost_alpha, after=None):
        cx, cy = iso.tile_center(vx, vy)
        position = (cx - sprites.ISO_FEET[0], cy - sprites.ISO_FEET[1] + 6)

        def draw(surface):
            shadow = pygame.Rect(0, 0, 28, 13)
            shadow.center = (cx, cy + 2)
            pygame.draw.ellipse(surface, (5, 7, 12), shadow)
            surface.blit(picture, position)
            if after is not None:
                after(surface, cx, cy)

        self._later(iso.depth_of(vx, vy) + 1.0 + extra_depth, draw)
        self._ghosts.append((picture, position, ghost_alpha))

    def _draw_guards(self, surface):
        """Queue every guard (they are painted with the scenery, in depth order)."""
        for index, guard in enumerate(self.game.security.guards):
            name = ("guard", index)
            vx, vy = self.visual_positions[name]
            angle = self.visual_angles[name]
            facing = (math.cos(angle), math.sin(angle))
            tone = self.light_tones[name]

            def torch(surface, cx, cy, facing=facing, tone=tone):
                sx = (facing[0] - facing[1]) * 13
                sy = (facing[0] + facing[1]) * 6.5
                fx.add_glow(surface, (cx + sx * 1.2, cy - 20 + sy * 1.2), 14,
                            mix_colors(GUARD_LIGHT_COLOR, DANGER_LIGHT_COLOR, tone), 150)

            self._queue_character(sprites.guard_iso(facing, self._frame(name), guard.mode == "chase"),
                                  vx, vy, 0.01, 84, torch)

    def _draw_thief(self, surface):
        """Queue the thief (painted with the scenery, in depth order)."""
        vx, vy = self.visual_positions["thief"]
        thief = self.game.thief
        self._queue_character(sprites.thief_iso(thief.facing, self._frame("thief"), thief.has_loot),
                              vx, vy, 0.02, 130)

    def _draw_ghosts(self, surface):
        """
        Show the cast and the loot faintly on top of everything.  Where they
        are in plain view this changes nothing; where a wall is in front of
        them they shine through it, so nothing important is ever lost.
        """
        for picture, position, alpha in self._ghosts:
            surface.blit(sprites.ghost(picture, alpha), position)
        vx, vy = self.visual_positions["thief"]                  # a small pointer above the thief
        cx, cy = iso.tile_center(vx, vy, 72 + math.sin(self.time * 5) * 2)
        pygame.draw.polygon(surface, COLORS["ink"], [(cx - 7, cy - 7), (cx + 7, cy - 7), (cx, cy + 3)])
        pygame.draw.polygon(surface, COLORS["accent"], [(cx - 5, cy - 6), (cx + 5, cy - 6), (cx, cy + 1)])

    def _draw_alert_bubbles(self, surface):
        """A red '!' above any guard that is chasing the thief."""
        font = get_font(18, True)
        for index, guard in enumerate(self.game.security.guards):
            if guard.mode != "chase":
                continue
            vx, vy = self.visual_positions[("guard", index)]
            bob = int(math.sin(self.time * 10) * 2)
            cx, cy = iso.tile_center(vx, vy, 70 - bob)
            bubble = pygame.Rect(0, 0, 20, 24)
            bubble.midbottom = (cx, cy)
            fx.blit_glow(surface, bubble.center, 20, COLORS["red"], 120)
            pygame.draw.rect(surface, COLORS["red"], bubble, border_radius=6)
            pygame.draw.polygon(surface, COLORS["red"], [(cx - 4, bubble.bottom - 1),
                                                         (cx + 4, bubble.bottom - 1),
                                                         (cx, bubble.bottom + 5)])
            draw_text(surface, "!", font, (255, 255, 255), bubble.center, "center")

    def _draw_pulses(self, surface):
        """Rings that spread over the floor from an event."""
        for x, y, color, age in self.pulses:
            progress = age / PULSE_TIME
            width = int(24 + 80 * fx.ease_out(progress))
            alpha = int(230 * (1 - progress))
            ring = pygame.Surface((width + 8, width // 2 + 8), pygame.SRCALPHA)
            pygame.draw.ellipse(ring, (color[0], color[1], color[2], alpha),
                                (4, 4, width, width // 2), 4)
            cx, cy = iso.tile_center(x, y)
            surface.blit(ring, (cx - width // 2 - 4, cy - width // 4 - 4))

    def _draw_floaters(self, surface):
        """Small labels that rise and fade above an event (e.g. "+$500")."""
        if not self._detailed():
            return
        font = get_font(20, True)
        for text, color, x, y, age in self.floaters:
            progress = age / FLOAT_TIME
            rise = 52 + 34 * fx.ease_out(progress)
            cx, cy = iso.tile_center(x, y, rise)
            alpha = 255 if progress < 0.6 else int(255 * (1 - progress) / 0.4)
            draw_text(surface, text, font, (0, 0, 0), (cx + 1, cy + 2), "center", alpha=alpha)
            draw_text(surface, text, font, color, (cx, cy), "center", alpha=alpha)

    # ------------------------------------------------------------------
    # Feedback around the map
    # ------------------------------------------------------------------
    def _draw_alert_frame(self, screen, rect):
        """The frame of the map: quiet when calm, glowing while the alert is raised."""
        level = self.game.alert_level
        if level == ALERT_CALM:
            pygame.draw.rect(screen, (34, 46, 70), rect.inflate(2, 2), 1)
            return
        color = COLORS["red"] if level == ALERT_ALARM else COLORS["orange"]
        beat = 0.5 + 0.5 * math.sin(self.time * (10 if level == ALERT_ALARM else 4))
        fx.edge_glow(screen, rect, color, 50 + 70 * beat if level == ALERT_ALARM else 60 * beat,
                     max(16, int(56 * self._view_scale)))
        pygame.draw.rect(screen, mix_colors((60, 30, 30), color, 0.5 + 0.5 * beat),
                         rect.inflate(4, 4), 2)

    def _draw_flash(self, surface):
        if self.flash_alpha <= 0:
            return
        fx.edge_glow(surface, surface.get_rect(), self.flash_color, self.flash_alpha * 2.0, 110)

    def _draw_toasts(self, screen, rect):
        font = get_font(16, True)
        y = rect.y + 14
        for text, color, age in self.toasts:
            fade = 1.0 if age < 2.0 else max(0.0, (TOAST_TIME - age) / 0.6)
            slide = int((1 - fx.ease_out(age / 0.25)) * -16)
            width = font.size(text)[0] + 48
            box = pygame.Rect(0, 0, width, 34)
            box.midtop = (rect.centerx, y + slide)
            panel = pygame.Surface(box.size, pygame.SRCALPHA)
            pygame.draw.rect(panel, (8, 11, 20, int(225 * fade)), panel.get_rect(), border_radius=5)
            pygame.draw.rect(panel, (color[0], color[1], color[2], int(255 * fade)),
                             (0, 0, 5, box.height), border_top_left_radius=5,
                             border_bottom_left_radius=5)
            pygame.draw.rect(panel, (color[0], color[1], color[2], int(120 * fade)),
                             panel.get_rect(), 1, border_radius=5)
            screen.blit(panel, box.topleft)
            draw_text(screen, text, font, color, (box.centerx + 3, box.centery), "center",
                      alpha=int(255 * fade))
            y += 40

    def draw_banner(self, screen, rect, title, subtitle):
        """A centred message over the lower part of the map."""
        box = pygame.Rect(0, 0, 560, 96)
        box.center = (rect.centerx, rect.bottom - 84)
        fx.draw_shadow(screen, box, 8, 18, 150)
        panel = pygame.Surface(box.size, pygame.SRCALPHA)
        panel.blit(fx.vertical_gradient(box.size, (16, 24, 40, 240), (8, 12, 22, 240)), (0, 0))
        screen.blit(panel, box.topleft)
        pygame.draw.rect(screen, COLORS["accent"], box, 1)
        pygame.draw.rect(screen, COLORS["accent"], (box.x, box.y, 4, box.height))
        draw_text(screen, title, get_font(34, False, "display"), COLORS["text"],
                  (box.centerx, box.y + 32), "center")
        pulse = 0.6 + 0.4 * math.sin(self.time * 4)
        draw_text(screen, subtitle, get_font(15),
                  mix_colors(COLORS["muted"], COLORS["accent"], pulse),
                  (box.centerx, box.y + 68), "center", max_width=box.width - 30)
