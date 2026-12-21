"""
renderer.py - Draws ONE game world (the vault and everything in it).

The renderer only READS the game; it never changes a rule, a position or a
timer.  The logical grid stays exactly as the game defines it (28 x 16 tiles);
only the way it is shown changed:

    2.5D            walls are raised blocks: a lit top and a shaded front face
    lighting        the vault is dark; torches, cameras, loot and the thief
                    carry light, and walls stop the light
    characters      upright figures that walk between tiles
    feedback        particles, rings, floating text, flashes and screen shake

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
from gui import fx, sprites
from gui.theme import COLORS, get_font, draw_text, mix_colors

# ---------------------------------------------------------------------------
# Sizes of the full-size map picture
# ---------------------------------------------------------------------------
TILE_SIZE = 40
MAP_COLUMNS = 28
MAP_ROWS = 16
MAP_WIDTH = MAP_COLUMNS * TILE_SIZE            # 1120
MAP_HEIGHT = MAP_ROWS * TILE_SIZE              # 640
WALL_FACE = 14                  # height of the visible front of a wall
FEET_OFFSET = 8                 # characters stand a little below the tile centre

PATH_COLOR = COLORS["accent"]

# Surface colours as they look in full light (the darkness is added later)
FLOOR_A = (88, 100, 134)
FLOOR_B = (94, 107, 142)
FLOOR_SEAM = (62, 73, 104)
RESTRICTED_A = (148, 70, 88)
RESTRICTED_B = (156, 75, 94)
RESTRICTED_SEAM = (112, 50, 66)
# Walls are not darkened by the light map, so these are their final colours.
WALL_TOP = (58, 72, 110)
WALL_TOP_INNER = (50, 63, 99)
WALL_TOP_LIGHT = (128, 148, 196)
WALL_TOP_DARK = (32, 41, 68)
WALL_FACE_TOP = (46, 54, 78)
WALL_FACE_BOTTOM = (20, 25, 40)
WALL_FACE_RIM = (96, 110, 146)
NOTHING = (255, 0, 255)         # the see-through colour of the wall layer

# Light
LIGHT_SCALE = 4                 # the light map is drawn 1/4 size, which blurs it nicely
LIGHT_RAY_COUNT = 48            # more rays = smoother cone edge
AMBIENT = (62, 70, 98)         # how much of the picture shows without any light
GUARD_LIGHT_COLOR = (255, 226, 160)
CAMERA_LIGHT_COLOR = (110, 215, 255)
DANGER_LIGHT_COLOR = (255, 70, 60)

DOOR_SLIDE_TIME = 0.45          # seconds a vault door takes to slide open or shut
TOAST_TIME = 2.6
PULSE_TIME = 0.6
FLOAT_TIME = 1.2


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
        self._sight_grid_doors = None
        self._door_tiles = self._find_door_tiles()
        self.static_layer = self._build_static_layer()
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
        self.show_risk = False      # H: colour the tiles by the learned risk
        self.risk_overlay = None
        self.path_tiles = []        # a planned path to draw (list of tiles)
        self.explored_tiles = set() # tiles a search has expanded
        self.frontier_tiles = set() # tiles a search is waiting to expand
        self._light_cache = {}
        self._motion = {}
        self._walk = {}             # name -> walk-cycle position
        self._trail = []            # where the thief has just been [x, y, age]
        self._alarm_mix = 0.0       # 0 = calm lighting, 1 = alarm lighting
        self._door_closed = {}      # door tile -> how far shut it is drawn (0 open .. 1 shut)
        self._loot_value = game.thief.loot_value
        self.snap_visuals()

    # ------------------------------------------------------------------
    # Static background (floor, shadows, walls) is drawn once
    # ------------------------------------------------------------------
    def _find_door_tiles(self):
        vault = self.game.vault
        return [(x, y) for y in range(vault.height) for x in range(vault.width)
                if vault.tile_at(x, y) in (DOOR, LOCKED_DOOR, OPEN_DOOR)]

    def _build_static_layer(self):
        vault = self.game.vault
        layer = pygame.Surface(self.map_surface.get_size())
        layer.fill((10, 13, 22))
        for y in range(vault.height):
            for x in range(vault.width):
                if not vault.is_wall(x, y):
                    self._draw_floor_tile(layer, self._tile_rect(x, y), x, y,
                                          vault.is_restricted(x, y))
        self._add_restricted_tape(layer, vault)
        self._add_wall_shadows(layer, vault)
        # The walls live on their own layer, drawn after the lighting, so the
        # building keeps its shape in the dark and light stops cleanly at walls.
        walls = pygame.Surface(self.map_surface.get_size())
        walls.fill(NOTHING)
        for y in range(vault.height):
            for x in range(vault.width):
                if vault.is_wall(x, y):
                    self._draw_wall_tile(walls, self._tile_rect(x, y), vault, x, y)
        walls.set_colorkey(NOTHING, pygame.RLEACCEL)
        self.wall_layer = walls
        return layer

    @staticmethod
    def _tile_noise(x, y):
        """A fixed pseudo-random number 0..255 for a tile (same every time)."""
        return ((x * 73856093) ^ (y * 19349663) ^ 0x5bd1e995) >> 3 & 255

    def _draw_floor_tile(self, layer, rect, x, y, restricted):
        noise = self._tile_noise(x, y)
        if restricted:
            base = RESTRICTED_A if (x + y) % 2 == 0 else RESTRICTED_B
            seam = RESTRICTED_SEAM
        else:
            base = FLOOR_A if (x + y) % 2 == 0 else FLOOR_B
            seam = FLOOR_SEAM
        shade = (noise % 7) - 3
        pygame.draw.rect(layer, tuple(max(0, c + shade) for c in base), rect)
        pygame.draw.line(layer, seam, rect.topleft, (rect.right - 1, rect.y))
        pygame.draw.line(layer, seam, rect.topleft, (rect.x, rect.bottom - 1))
        light = tuple(min(255, c + 12) for c in base)
        pygame.draw.line(layer, light, (rect.x + 1, rect.y + 1), (rect.right - 2, rect.y + 1))
        if restricted:
            old_clip = layer.get_clip()
            layer.set_clip(rect)
            for offset in range(8, TILE_SIZE * 2, 16):          # faint warning stripes
                pygame.draw.line(layer, RESTRICTED_SEAM, (rect.x + offset, rect.y),
                                 (rect.x, rect.y + offset), 2)
            layer.set_clip(old_clip)
        elif noise % 19 == 0:                                   # a floor vent
            vent = pygame.Rect(rect.x + 11, rect.y + 13, 18, 14)
            pygame.draw.rect(layer, (34, 42, 62), vent, border_radius=2)
            for row in range(3):
                pygame.draw.line(layer, (84, 96, 126), (vent.x + 3, vent.y + 3 + row * 4),
                                 (vent.right - 4, vent.y + 3 + row * 4))
        elif noise % 23 == 0:                                   # four floor bolts
            for dx, dy in ((7, 7), (32, 7), (7, 32), (32, 32)):
                layer.set_at((rect.x + dx, rect.y + dy), (120, 134, 166))

    def _add_restricted_tape(self, layer, vault):
        """A dashed warning line where a restricted zone meets normal floor."""
        tape = (232, 96, 84)
        for y in range(vault.height):
            for x in range(vault.width):
                if vault.is_wall(x, y) or not vault.is_restricted(x, y):
                    continue
                rect = self._tile_rect(x, y)
                edges = (((x, y - 1), rect.topleft, rect.topright),
                         ((x, y + 1), rect.bottomleft, rect.bottomright),
                         ((x - 1, y), rect.topleft, rect.bottomleft),
                         ((x + 1, y), rect.topright, rect.bottomright))
                for (nx, ny), start, end in edges:
                    if vault.is_wall(nx, ny) or vault.is_restricted(nx, ny):
                        continue
                    for step in range(0, TILE_SIZE, 10):
                        a = (start[0] + (end[0] - start[0]) * step / TILE_SIZE,
                             start[1] + (end[1] - start[1]) * step / TILE_SIZE)
                        b = (start[0] + (end[0] - start[0]) * (step + 6) / TILE_SIZE,
                             start[1] + (end[1] - start[1]) * (step + 6) / TILE_SIZE)
                        pygame.draw.line(layer, tape, a, b, 2)

    def _add_wall_shadows(self, layer, vault):
        """Soft shadows on the floor below and beside walls give the map depth."""
        depth = 18
        shade_down = pygame.Surface((TILE_SIZE, depth), pygame.SRCALPHA)
        for row in range(depth):
            pygame.draw.line(shade_down, (0, 0, 0, int(150 * (1 - row / depth) ** 2)),
                             (0, row), (TILE_SIZE, row))
        shade_right = pygame.Surface((12, TILE_SIZE), pygame.SRCALPHA)
        for column in range(12):
            pygame.draw.line(shade_right, (0, 0, 0, int(100 * (1 - column / 12) ** 2)),
                             (column, 0), (column, TILE_SIZE))
        for y in range(vault.height):
            for x in range(vault.width):
                if vault.is_wall(x, y):
                    continue
                if vault.is_wall(x, y - 1):
                    layer.blit(shade_down, (x * TILE_SIZE, y * TILE_SIZE + WALL_FACE))
                if vault.is_wall(x - 1, y):
                    layer.blit(shade_right, (x * TILE_SIZE, y * TILE_SIZE))

    def _draw_wall_tile(self, layer, rect, vault, x, y):
        """A raised block: its top, and (if open floor lies below) its front face."""
        pygame.draw.rect(layer, WALL_TOP, rect)
        inner = rect.inflate(-10, -10)
        pygame.draw.rect(layer, WALL_TOP_INNER, inner, border_radius=2)
        if not vault.is_wall(x, y - 1):
            pygame.draw.rect(layer, WALL_TOP_LIGHT, (rect.x, rect.y, rect.width, 2))
        if not vault.is_wall(x - 1, y):
            pygame.draw.rect(layer, WALL_TOP_LIGHT, (rect.x, rect.y, 2, rect.height))
        if not vault.is_wall(x + 1, y):
            pygame.draw.rect(layer, WALL_TOP_DARK, (rect.right - 2, rect.y, 2, rect.height))
        if not vault.is_wall(x, y + 1) and y + 1 < vault.height:
            face = pygame.Rect(rect.x, rect.bottom, rect.width, WALL_FACE)
            layer.blit(fx.vertical_gradient(face.size, WALL_FACE_TOP, WALL_FACE_BOTTOM), face)
            pygame.draw.line(layer, WALL_FACE_RIM, face.topleft, (face.right - 1, face.y))
            pygame.draw.line(layer, (8, 10, 18), (face.x, face.bottom - 1),
                             (face.right - 1, face.bottom - 1))
            if self._tile_noise(x, y) % 3 == 0:                 # a panel seam
                pygame.draw.line(layer, (30, 36, 56), (face.x, face.y + 2),
                                 (face.x, face.bottom - 2))
        elif vault.is_wall(x, y + 1):
            pygame.draw.line(layer, WALL_TOP_INNER, (rect.x + 2, rect.bottom - 1),
                             (rect.right - 3, rect.bottom - 1))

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
        self.particles.emit(self._pixel_center(*tile), color, sparks, speed=150, life=0.7,
                            size=5, gravity=120)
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
        surface.blit(self.wall_layer, (0, 0))
        self._draw_doors(surface)
        self._draw_risk(surface)
        self._draw_trail(surface)
        self._draw_search(surface)
        self._draw_last_seen(surface)
        self._draw_items(surface)
        self._draw_cameras(surface)
        self._draw_thief_glow(surface)
        self._draw_guards(surface)
        self._draw_thief(surface)
        self._draw_alert_bubbles(surface)
        self._draw_pulses(surface)
        self.particles.draw(surface)
        self._draw_floaters(surface)

    def _tile_rect(self, x, y):
        return pygame.Rect(x * TILE_SIZE, y * TILE_SIZE, TILE_SIZE, TILE_SIZE)

    def _pixel_center(self, x, y):
        return (int(x * TILE_SIZE + TILE_SIZE / 2), int(y * TILE_SIZE + TILE_SIZE / 2))

    def _detailed(self):
        """False on the small race maps, where small text would be unreadable."""
        return self._view_scale > 0.55

    def _draw_search(self, surface):
        """Search results: expanded tiles, waiting tiles and the planned path."""
        if self.explored_tiles or self.frontier_tiles:
            shade = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
            for x, y in self.explored_tiles:
                pygame.draw.rect(shade, (168, 140, 255, 84), self._tile_rect(x, y).inflate(-6, -6),
                                 border_radius=6)
            beat = 150 + int(90 * math.sin(self.time * 8))
            for x, y in self.frontier_tiles:
                pygame.draw.rect(shade, (255, 158, 54, beat), self._tile_rect(x, y).inflate(-8, -8),
                                 3, border_radius=6)
            surface.blit(shade, (0, 0))
        if len(self.path_tiles) > 1:
            points = [self._pixel_center(x, y) for x, y in self.path_tiles]
            color = self.path_color
            wide = 5 if self._detailed() else 9
            pygame.draw.lines(surface, mix_colors(color, (0, 0, 0), 0.55), False, points, wide + 6)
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
            fx.blit_glow(surface, points[-1], 22, color, 150)
            pygame.draw.circle(surface, color, points[-1], 13, 4)

    def _draw_doors(self, surface):
        vault = self.game.vault
        relocked = self.game.relocked_doors
        for x, y in self._door_tiles:
            tile = vault.tile_at(x, y)
            rect = self._tile_rect(x, y)
            # A door in a horizontal wall has walls to its left and right.
            horizontal = vault.is_wall(x - 1, y) and vault.is_wall(x + 1, y)
            ratio = None
            if tile == LOCKED_DOOR and (x, y) in relocked:
                ratio = relocked[(x, y)] / float(DOOR_LOCK_TICKS)
            draw_door(surface, rect, horizontal, tile, self.time, ratio,
                      self._door_closed.get((x, y)))

    def _draw_exit(self, surface):
        exit_x, exit_y = self.game.vault.exit_pos
        active = self.game.thief.loot_count >= REQUIRED_LOOT
        pulse = (math.sin(self.time * 3.0) + 1) / 2
        draw_exit(surface, self._tile_rect(exit_x, exit_y), active, pulse, self.time)

    def _draw_items(self, surface):
        for (x, y), kind in self.game.vault.items.items():
            cx, cy = self._pixel_center(x, y)
            bob = math.sin(self.time * 3.0 + x * 0.9 + y * 1.7) * 2.5
            shadow = pygame.Rect(0, 0, 22 - int(bob), 7)
            shadow.center = (cx, cy + 14)
            pygame.draw.ellipse(surface, (8, 10, 18), shadow)
            color = {ITEM_KEY: COLORS["gold"], ITEM_GOLD: COLORS["gold"],
                     ITEM_GEM: COLORS["purple"], ITEM_ENERGY: COLORS["green"]}.get(kind)
            if color is None:
                continue
            fx.blit_glow(surface, (cx, cy), 26, color, 60)
            picture = sprites.item({ITEM_KEY: "key", ITEM_GOLD: "gold", ITEM_GEM: "gem",
                                    ITEM_ENERGY: "energy"}[kind])
            surface.blit(picture, picture.get_rect(center=(cx, int(cy - 3 + bob))))
            twinkle = math.sin(self.time * 4.0 + x * 2.3 + y * 1.1)
            if twinkle > 0.55 and kind != ITEM_ENERGY:           # a glint
                size = int(3 + 7 * (twinkle - 0.55) / 0.45)
                sx, sy = cx + 8, int(cy - 12 + bob)
                pygame.draw.line(surface, (255, 255, 255), (sx - size, sy), (sx + size, sy), 2)
                pygame.draw.line(surface, (255, 255, 255), (sx, sy - size), (sx, sy + size), 2)

    # ------------------------------------------------------------------
    # Light.  A small "light map" starts as the ambient colour, every light is
    # added to it, and the result is multiplied over the picture: places no
    # light reaches stay dark.  Cones are traced with rays so walls stop them.
    # ------------------------------------------------------------------
    def _draw_lights(self, surface):
        game = self.game
        lightmap = self._lightmap
        alarm = self._alarm_mix
        beat = 0.5 + 0.5 * math.sin(self.time * (9 if game.alert_level == ALERT_ALARM else 3))
        ambient = mix_colors(AMBIENT, (112, 56, 64), alarm * (0.25 + 0.25 * beat))
        lightmap.fill(ambient)

        for (x, y), kind in game.vault.items.items():
            color = {ITEM_KEY: (150, 116, 40), ITEM_GOLD: (150, 116, 40),
                     ITEM_GEM: (104, 84, 170), ITEM_ENERGY: (40, 130, 96)}.get(kind)
            if color:
                self._add_light(self._pixel_center(x, y), 62, color)
        vault = game.vault
        for x, y in self._door_tiles:
            tile = vault.tile_at(x, y)
            if tile == LOCKED_DOOR:
                self._add_light(self._pixel_center(x, y), 52, (150, 50, 50))
            elif tile == OPEN_DOOR:
                self._add_light(self._pixel_center(x, y), 52, (40, 120, 96))
        exit_active = game.thief.loot_count >= REQUIRED_LOOT
        self._add_light(self._pixel_center(*vault.exit_pos), 84 if exit_active else 56,
                        (56, 170, 124) if exit_active else (30, 80, 64))

        for index, camera in enumerate(game.security.cameras):
            name = ("camera", index)
            origin = self._pixel_center(camera.x, camera.y)
            color = mix_colors(CAMERA_LIGHT_COLOR, DANGER_LIGHT_COLOR, self.light_tones[name])
            self._add_cone(name, origin, self.visual_angles[name], CAMERA_VIEW_RANGE, color, 0.95)
            self._add_light(origin, 44, mix_colors((0, 0, 0), color, 0.6))

        for index, _guard in enumerate(game.security.guards):
            name = ("guard", index)
            vx, vy = self.visual_positions[name]
            origin = self._pixel_center(vx, vy)
            color = mix_colors(GUARD_LIGHT_COLOR, DANGER_LIGHT_COLOR, self.light_tones[name])
            self._add_cone(name, origin, self.visual_angles[name], GUARD_VIEW_RANGE, color, 0.9)
            self._add_light(origin, 58, mix_colors((0, 0, 0), color, 0.62))

        vx, vy = self.visual_positions["thief"]
        self._add_light(self._pixel_center(vx, vy), 118, (96, 140, 168))
        for x, y, color, age in self.bursts:                      # a pick-up flashes
            fade = 1 - age / 0.5
            self._add_light(self._pixel_center(x, y), 150, mix_colors((0, 0, 0), color, fade))

        pygame.transform.smoothscale(lightmap, self._lightmap_full.get_size(), self._lightmap_full)
        surface.blit(self._lightmap_full, (0, 0), special_flags=pygame.BLEND_RGB_MULT)
        if self.show_debug_tiles:
            self._draw_debug_tiles(surface)

    def _light_picture(self, radius, color):
        """A round light for the light map: bright in the middle, black at the rim."""
        key = ("light", radius, tuple(c // 6 for c in color))

        def build():
            picture = pygame.Surface((radius * 2, radius * 2))
            for step in range(radius):
                ring = radius - step
                fade = (step / radius) ** 1.5
                pygame.draw.circle(picture, tuple(int(c * fade) for c in color),
                                   (radius, radius), ring)
            return picture

        return fx.remember(key, build)

    def _add_light(self, origin, radius, color):
        """Add a round light (sizes in map pixels) to the light map."""
        small = max(3, radius // LIGHT_SCALE)
        self._lightmap.blit(self._light_picture(small, color),
                            (origin[0] // LIGHT_SCALE - small, origin[1] // LIGHT_SCALE - small),
                            special_flags=pygame.BLEND_RGB_ADD)

    def _add_cone(self, name, origin, angle, view_range, color, strength):
        """
        Add one cone of light (90 degrees wide) to the light map.

        Building a cone is the most expensive part of drawing, so the result
        is remembered and reused until the light moves, turns or changes colour.
        """
        radius = int(view_range * TILE_SIZE + TILE_SIZE // 2)
        cache_key = (origin[0] // 2, origin[1] // 2, round(angle, 2),
                     tuple(c // 8 for c in color),
                     len(self.game.vault.locked_door_positions()))
        cached = self._light_cache.get(name)
        if cached is None or cached[0] != cache_key:
            cached = (cache_key, self._build_cone(origin, angle, radius, color, strength))
            self._light_cache[name] = cached
        small = radius // LIGHT_SCALE
        self._lightmap.blit(cached[1], (origin[0] // LIGHT_SCALE - small,
                                        origin[1] // LIGHT_SCALE - small),
                            special_flags=pygame.BLEND_RGB_ADD)

    def _build_cone(self, origin, angle, radius, color, strength):
        """Create the picture of a light cone (see _add_cone), at light-map size."""
        small = radius // LIGHT_SCALE
        corner = (origin[0] // LIGHT_SCALE - small, origin[1] // LIGHT_SCALE - small)
        half_angle = math.pi / 4
        points = [(origin[0] / LIGHT_SCALE - corner[0], origin[1] / LIGHT_SCALE - corner[1])]
        for i in range(LIGHT_RAY_COUNT + 1):
            ray_angle = angle - half_angle + (2 * half_angle) * i / LIGHT_RAY_COUNT
            hit = self._trace_ray(origin, ray_angle, radius)
            points.append((hit[0] / LIGHT_SCALE - corner[0], hit[1] / LIGHT_SCALE - corner[1]))
        mask = pygame.Surface((small * 2, small * 2))
        pygame.draw.polygon(mask, (255, 255, 255), points)
        light = self._light_picture(small, tuple(int(c * strength) for c in color)).copy()
        light.blit(mask, (0, 0), special_flags=pygame.BLEND_RGB_MULT)
        return light

    def _trace_ray(self, origin, angle, max_distance):
        """
        Follow a ray tile by tile until it meets a wall.  Returns the end point
        in pixels.  The light reaches a little way onto the wall it hits.
        """
        dx = math.cos(angle)
        dy = math.sin(angle)
        blocked = self._sight_grid()
        columns = len(blocked[0])
        rows = len(blocked)
        x = origin[0] / TILE_SIZE
        y = origin[1] / TILE_SIZE
        tile_x, tile_y = int(x), int(y)
        step_x = 1 if dx > 0 else -1
        step_y = 1 if dy > 0 else -1
        far = float("inf")
        delta_x = abs(1 / dx) if dx else far
        delta_y = abs(1 / dy) if dy else far
        next_x = ((tile_x + (dx > 0)) - x) / dx if dx else far
        next_y = ((tile_y + (dy > 0)) - y) / dy if dy else far
        limit = max_distance / TILE_SIZE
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
                travelled = min(limit, travelled + 0.3)
                break
        return (origin[0] + dx * travelled * TILE_SIZE, origin[1] + dy * travelled * TILE_SIZE)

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

    def _draw_thief_glow(self, surface):
        """A cool glow under the thief so they stand out in the dark."""
        vx, vy = self.visual_positions["thief"]
        cx, cy = self._pixel_center(vx, vy)
        fx.blit_glow(surface, (cx, cy + 4), 34, COLORS["accent"], 70)

    def _draw_trail(self, surface):
        """Fading marks where the thief has just walked."""
        for x, y, age in self._trail:
            fade = 1 - age / 1.4
            cx, cy = self._pixel_center(x, y)
            size = int(2 + 3 * fade)
            pygame.draw.circle(surface, mix_colors((20, 30, 46), COLORS["accent"], fade * 0.55),
                               (cx, cy + FEET_OFFSET + 4), size)

    def _draw_last_seen(self, surface):
        """A marker on the tile where security last saw the thief."""
        tile = self.game.last_known_pos
        if tile is None or self.game.alert_level == ALERT_CALM:
            return
        cx, cy = self._pixel_center(*tile)
        beat = (self.time * 1.6) % 1.0
        color = COLORS["red"] if self.game.alert_level == ALERT_ALARM else COLORS["orange"]
        ring = pygame.Surface((96, 96), pygame.SRCALPHA)
        pygame.draw.circle(ring, color + (int(220 * (1 - beat)),), (48, 48), int(10 + 34 * beat), 3)
        surface.blit(ring, (cx - 48, cy - 48))
        for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):          # corner brackets
            corner = (cx + dx * 17, cy + dy * 17)
            pygame.draw.lines(surface, color, False,
                              [(corner[0] - dx * 8, corner[1]), corner,
                               (corner[0], corner[1] - dy * 8)], 3)
        if self._detailed():
            draw_text(surface, "LAST SEEN", get_font(13, True), color, (cx, cy - 26), "midbottom",
                      shadow=(0, 0, 0))

    def toggle_risk(self):
        """H: show or hide the learned risk of every tile (read-only)."""
        self.show_risk = not self.show_risk
        if self.show_risk and self.risk_overlay is None:
            from gui.risk_overlay import RiskOverlay
            self.risk_overlay = RiskOverlay(self.game)
        return self.show_risk

    def _draw_risk(self, surface):
        if not self.show_risk or self.risk_overlay is None:
            return
        overlay = self.risk_overlay
        overlay.update(surface.get_size(), lambda x, y: self._tile_rect(x, y))
        overlay.draw(surface)
        if self._detailed():
            text = {"ready": "LEARNED RISK  (H to hide)", "loading": "LOADING RISK MODEL...",
                    "unavailable": "RISK MODEL NOT AVAILABLE"}[overlay.status]
            draw_text(surface, text, get_font(13, True), (255, 255, 255), (12, 10),
                      shadow=(0, 0, 0))

    def _draw_debug_tiles(self, surface):
        """Press F1 to see the exact tiles the game uses for detection."""
        debug = pygame.Surface(self.map_surface.get_size(), pygame.SRCALPHA)
        for camera in self.game.security.cameras:
            for x, y in camera.visible_tiles:
                pygame.draw.rect(debug, (56, 214, 255, 130), self._tile_rect(x, y).inflate(-2, -2), 2)
        for guard in self.game.security.guards:
            for x, y in guard.visible_tiles:
                pygame.draw.rect(debug, (255, 200, 64, 150), self._tile_rect(x, y).inflate(-4, -4), 2)
        surface.blit(debug, (0, 0))

    def _draw_cameras(self, surface):
        alarm = self.game.alert_level == ALERT_ALARM
        blink = int(self.time * 2) % 2 == 0
        for index, camera in enumerate(self.game.security.cameras):
            cx, cy = self._pixel_center(camera.x, camera.y)
            angle = self.visual_angles[("camera", index)]
            seeing = self.light_tones[("camera", index)] > 0.5
            picture = sprites.camera(angle, alarm or seeing)
            surface.blit(picture, picture.get_rect(center=(cx, cy)))
            lens = (cx + math.cos(angle) * 14, cy + math.sin(angle) * 14)
            fx.add_glow(surface, lens, 12, COLORS["red"] if (alarm or seeing) else COLORS["accent"], 170)
            if blink:
                surface.fill(COLORS["red"], (cx - 9, cy - 9, 3, 3))

    def _draw_character_shadow(self, surface, cx, cy):
        shadow = pygame.Rect(0, 0, 30, 11)
        shadow.center = (cx, cy + FEET_OFFSET + 5)
        pygame.draw.ellipse(surface, (6, 8, 14), shadow)

    def _blit_character(self, surface, picture, cx, cy):
        surface.blit(picture, (cx - sprites.FEET[0], cy + FEET_OFFSET + 6 - sprites.FEET[1]))

    def _draw_guards(self, surface):
        for index, guard in enumerate(self.game.security.guards):
            name = ("guard", index)
            vx, vy = self.visual_positions[name]
            cx, cy = self._pixel_center(vx, vy)
            angle = self.visual_angles[name]
            facing = (math.cos(angle), math.sin(angle))
            chasing = guard.mode == "chase"
            self._draw_character_shadow(surface, cx, cy)
            self._blit_character(surface, sprites.guard(facing, self._frame(name), chasing), cx, cy)
            torch = (cx + facing[0] * 19, cy + facing[1] * 16 + 2)
            tone = self.light_tones[name]
            fx.add_glow(surface, torch, 14,
                        mix_colors(GUARD_LIGHT_COLOR, DANGER_LIGHT_COLOR, tone), 150)

    def _draw_thief(self, surface):
        vx, vy = self.visual_positions["thief"]
        cx, cy = self._pixel_center(vx, vy)
        thief = self.game.thief
        self._draw_character_shadow(surface, cx, cy)
        self._blit_character(surface, sprites.thief(thief.facing, self._frame("thief"),
                                                    thief.has_loot), cx, cy)

    def _draw_alert_bubbles(self, surface):
        """A red '!' above any guard that is chasing the thief."""
        font = get_font(18, True)
        for index, guard in enumerate(self.game.security.guards):
            if guard.mode != "chase":
                continue
            vx, vy = self.visual_positions[("guard", index)]
            cx, cy = self._pixel_center(vx, vy)
            bob = int(math.sin(self.time * 10) * 2)
            bubble = pygame.Rect(0, 0, 20, 24)
            bubble.midbottom = (cx, cy - 40 + bob)
            fx.blit_glow(surface, bubble.center, 20, COLORS["red"], 120)
            pygame.draw.rect(surface, COLORS["red"], bubble, border_radius=6)
            pygame.draw.polygon(surface, COLORS["red"], [(cx - 4, bubble.bottom - 1),
                                                         (cx + 4, bubble.bottom - 1),
                                                         (cx, bubble.bottom + 5)])
            draw_text(surface, "!", font, (255, 255, 255), bubble.center, "center")

    def _draw_pulses(self, surface):
        for x, y, color, age in self.pulses:
            progress = age / PULSE_TIME
            radius = int(10 + 34 * fx.ease_out(progress))
            alpha = int(230 * (1 - progress))
            ring = pygame.Surface((radius * 2 + 6, radius * 2 + 6), pygame.SRCALPHA)
            pygame.draw.circle(ring, (color[0], color[1], color[2], alpha),
                               (radius + 3, radius + 3), radius, 4)
            cx, cy = self._pixel_center(x, y)
            surface.blit(ring, (cx - radius - 3, cy - radius - 3))

    def _draw_floaters(self, surface):
        """Small labels that rise and fade above an event (e.g. "+$500")."""
        if not self._detailed():
            return
        font = get_font(20, True)
        for text, color, x, y, age in self.floaters:
            progress = age / FLOAT_TIME
            cx, cy = self._pixel_center(x, y)
            rise = 30 + 34 * fx.ease_out(progress)
            alpha = 255 if progress < 0.6 else int(255 * (1 - progress) / 0.4)
            draw_text(surface, text, font, (0, 0, 0), (cx + 1, cy - rise + 2), "center", alpha=alpha)
            draw_text(surface, text, font, color, (cx, cy - rise), "center", alpha=alpha)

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
