"""
board.py - Draws a campaign vault.

The picture is built in layers, back to front:

    floor        tiles with thin seams, red restricted rooms edged with warning
                 tape, soft shadows beside the walls, door rails, the exit pad
    beams        what cameras (purple) and guards (yellow, red when chasing)
                 can see.  The coloured tiles ARE the rule: the game's own
                 visible_tiles sets are drawn, nothing is estimated.
    items        key, loot, energy cells
    rows         for every row from top to bottom: its wall blocks, then the
                 people standing in that row.  A block is a slab with a lit top
                 and a darker front: teal or pink inside the vault, riveted navy
                 with brass plates for the outer frame.  Blocks are a little taller than
                 a tile, so someone behind a block is partly hidden by it and
                 someone in front overlaps it.  That gives the room its depth.
                 Guards are drawn gliding from tile to tile at their own even
                 pace (see Walker) and acting out what they are doing (see
                 draw_guard): the sleepy one lies down to sleep, the nervous
                 one shivers, the heavy one waddles, the runner leans into it.
    effects      smoke, stun stars, thrown shoes, the wind-up mouse, pop-up words
    UV torch     once it is on, the answer every red lock wants, written over the lock
    darkness     on the Blackout job everything is dark except near the thief
                 and inside torch and camera beams; in a power cut the thief
                 sees only itself, the guards, the cameras and their beams

Board never changes the game.  It only reads it.
"""

import math
import random

import pygame

from gui import hires
from environment import security as guard_rules
from environment.security import MODE_CHASE, MODE_RETURN
from environment.vault import WALL, DOOR, LOCKED_DOOR, OPEN_DOOR, ITEM_KEY, ITEM_GOLD, ITEM_GEM, ITEM_ENERGY
from gui.product import kit

TILE = 40
BOARD_X, BOARD_Y = 80, 40
COLUMNS, ROWS = 28, 16
BOARD_W, BOARD_H = COLUMNS * TILE, ROWS * TILE
LIFT = 8                    # how far a block's top is raised above the floor

# The tiles are drawn the way the team's reference build draws them.
FLOOR_FILL = (255, 182, 132)        # a tile; every tile is up to 4 shades warmer (see tile_noise)
FLOOR_LIGHT = (255, 184, 129)       # its right and bottom edge
FLOOR_SEAM = (241, 157, 114)        # its top and left edge: the thin line between two tiles
FLOOR_SPECK = (228, 133, 104)
RED_FILL = (248, 146, 126)          # the same three for a restricted tile
RED_LIGHT = (233, 135, 115)
RED_SEAM = (216, 111, 111)
TAPE = (232, 96, 84)                # the dashed line where a restricted room meets plain floor
PAINTS = {      # rim, front, top, lit edge of the top, shine
    "teal": ((19, 65, 75), (0, 116, 102), (10, 183, 141), (49, 219, 174), (147, 249, 203)),
    "pink": ((83, 32, 73), (181, 54, 116), (242, 104, 160), (255, 152, 174), (255, 207, 204)),
    "frame": ((23, 49, 74), (53, 64, 117), (70, 87, 148), (103, 124, 189), (164, 190, 235)),
}
PLATE = (255, 203, 101)             # the brass plates on the outer frame
CLEAR = (255, 0, 255)               # stands for "nothing here" in a piece of wall (see Board._wall_pieces)
SHADE_BELOW, SHADE_BESIDE = 18, 12  # how far a wall's shadow reaches over the floor (pixels)
ITEM_ART = {ITEM_KEY: "props/key", ITEM_GOLD: "props/gold", ITEM_GEM: "props/gem", ITEM_ENERGY: "props/energy"}
SHOT_ART = {"laibah": ("props/heel", "THAK!"), "sarah": ("props/pin", "BONK!"), "faiq": ("props/gum", "POP!")}
THIEF_HEIGHT = 56
GUARD_HEIGHT = 60
BEAM_CAMERA = (176, 112, 255)       # what a camera sees
BEAM_GUARD = (255, 222, 64)         # a guard's torch
BEAM_CHASE = (255, 72, 72)          # the torch of a guard that is chasing
THIEF_GLOW = 46                     # in a power cut the thief only sees itself (pixels)
GUARD_GLOW = 84                     # ...and about two tiles around every guard
CAMERA_GLOW = 40
FRAMES_PER_TILE = 2.4               # walk drawings per tile walked: the feet keep time with the floor
CATCH_UP_AFTER = 1.4                # a figure drawn this many tiles behind its real place starts to hurry
SETTLE_SPEED = 9.0                  # tiles a second, when the game is not running or the guard is out
PAUSED_AFTER = 0.15                 # seconds without a tick before the figures walk to their real tiles
LIE_DOWN_TIME = 0.35                # seconds the sleepy guard takes to lie down or to get back up
DROWSY_TICKS = 16                   # ...and he nods on his feet for two seconds before he drops
SHADOW = (120, 76, 60)


def centre(tile):
    return (BOARD_X + tile[0] * TILE + TILE // 2, BOARD_Y + tile[1] * TILE + TILE // 2)


def tile_at(pixel):
    x = (pixel[0] - BOARD_X) // TILE
    y = (pixel[1] - BOARD_Y) // TILE
    return (x, y) if 0 <= x < COLUMNS and 0 <= y < ROWS else None


def tile_noise(x, y):
    """A fixed number 0..255 for a tile, the same every time: small differences from tile to tile."""
    return ((x * 73856093) ^ (y * 19349663) ^ 0x5bd1e995) >> 3 & 255


UNIFORM_HUES = (220.0, 300.0)       # the lavender shirt and the purple trousers and cap of the drawing


def dye_uniform(image, hue):
    """
    A copy of a guard picture with the uniform dyed to another hue (degrees).
    Only the uniform's own colours are touched: skin, shoes, torch, badge and
    the black face keep theirs.  Light and dark stay as drawn, so the shirt is
    still lighter than the trousers.  Without numpy the picture is returned as it is.
    """
    try:
        import numpy
        dyed = image.copy()
        for part in hires.versions(dyed):               # the picture, and its sharp version if it has one
            _dye(numpy, pygame.surfarray.pixels3d(part), hue)
    except (ImportError, pygame.error):
        return image
    return dyed


def _dye(numpy, pixels, hue):
    """Change the uniform's hue in one array of pixels (see dye_uniform)."""
    colour = pixels.astype(numpy.float32) / 255.0
    red, green, blue = colour[..., 0], colour[..., 1], colour[..., 2]
    high, low = colour.max(axis=2), colour.min(axis=2)
    spread = high - low
    safe = numpy.where(spread == 0, 1.0, spread)
    old_hue = numpy.where(high == red, ((green - blue) / safe) % 6.0,
                          numpy.where(high == green, (blue - red) / safe + 2.0, (red - green) / safe + 4.0)) * 60.0
    strength = numpy.where(high == 0, 0.0, spread / numpy.where(high == 0, 1.0, high))
    uniform = (strength > 0.15) & (high > 0.12) & (old_hue >= UNIFORM_HUES[0]) & (old_hue <= UNIFORM_HUES[1])
    strength = numpy.minimum(1.0, strength * 1.7 + 0.12)       # bolder than the pale original, so kinds stand apart
    sector = (hue % 360.0) / 60.0
    part = sector - int(sector)
    p, q, t = high * (1 - strength), high * (1 - part * strength), high * (1 - (1 - part) * strength)
    new = [(high, t, p), (q, high, p), (p, high, t), (p, q, high), (t, p, high), (high, p, q)][int(sector) % 6]
    for channel in range(3):
        pixels[..., channel] = numpy.where(uniform, numpy.clip(new[channel] * 255.0, 0, 255),
                                           pixels[..., channel]).astype(pixels.dtype)


def reshape(image, shape):
    """
    A copy of a picture with a different physique.  'shape' is a list of
    (how far down, how wide) points; every row of the picture is widened or
    narrowed about the middle by the width found between the two nearest points.
    """
    return hires.both(image, lambda plain: _reshape(plain, shape))


def _reshape(image, shape):
    width, height = image.get_size()
    widest = max(factor for _where, factor in shape)
    canvas = pygame.Surface((int(width * widest) + 2, height), pygame.SRCALPHA)
    for y in range(height):
        where = y / float(max(1, height - 1))
        factor = shape[-1][1]
        for (top, top_factor), (bottom, bottom_factor) in zip(shape, shape[1:]):
            if top <= where <= bottom:
                factor = top_factor + (bottom_factor - top_factor) * (where - top) / max(1e-6, bottom - top)
                break
        row = pygame.transform.smoothscale(image.subsurface((0, y, width, 1)), (max(1, int(width * factor)), 1))
        canvas.blit(row, ((canvas.get_width() - row.get_width()) // 2, y))
    box = canvas.get_bounding_rect()
    return canvas.subsurface((box.x, 0, max(1, box.width), height)).copy()


def guard_picture(name, kind, flip=False, height=GUARD_HEIGHT):
    """A guard picture for his kind: its own uniform colour and its own build
    (the heavy one wide, the runner tall and thin, the new boy small)."""
    def build():
        image = kit.picture(name, int(height * kind.tall), flip)
        if kind.uniform is not None:
            image = dye_uniform(image, kind.uniform)
        if kind.shape:
            return reshape(image, kind.shape)       # a real belly, real thin legs, real shoulders
        if kind.wide == 1.0:
            return image
        return pygame.transform.smoothscale(image, (int(image.get_width() * kind.wide), image.get_height()))
    return kit.remember(("guard_build", name, kind.key, flip, height), build)


ASLEEP = "guard/dazed0"     # feet together, hands to his face: laid on his back, this is a man asleep


def pose_picture(name, kind, flip=False, height=GUARD_HEIGHT):
    """A guard picture for his kind.  The sleeping pose is drawn without the loose
    sweat drops that belong to the dazed drawing it is borrowed from."""
    if name != ASLEEP:
        return guard_picture(name, kind, flip, height)

    def body_only(image):
        body = pygame.mask.from_surface(image).connected_component()       # the man, not the drops
        return body.to_surface(setsurface=image, unsetcolor=(0, 0, 0, 0))
    return kit.remember(("guard_asleep_pose", kind.key, flip, height),
                        lambda: hires.both(guard_picture(name, kind, flip, height), body_only))


def turned(name, kind, flip, height, angle):
    """A guard picture turned 'angle' degrees anticlockwise, remembered per whole degree."""
    angle = int(round(angle))
    if angle == 0:
        return pose_picture(name, kind, flip, height)
    return kit.remember(("guard_turned", name, kind.key, flip, height, angle),
                        lambda: pygame.transform.rotozoom(pose_picture(name, kind, flip, height), angle, 1.0))


def _cloud(surface, spot, radius):
    """A little comic cloud: dust at a runner's heels, breath from a tired guard."""
    if radius >= 1.5:
        pygame.draw.circle(surface, kit.INK, spot, radius + 1.5)
        pygame.draw.circle(surface, kit.CREAM, spot, radius)


def _drop(surface, spot, size):
    pygame.draw.circle(surface, kit.INK, spot, size + 1)
    pygame.draw.circle(surface, (150, 214, 255), spot, size)


def draw_guard(surface, feet, kind, time, walked=0.0, moving=False, flip=False, height=GUARD_HEIGHT,
               lying=0.0, drowsy=False, chasing=False, stunned=False, shadow=SHADOW):
    """
    Draw one guard doing what he is doing, and return the rectangle he fills.

    feet      where he stands (middle of the bottom of the picture)
    walked    tiles he has walked so far: it picks the walk drawing, so his
              feet move with the ground and a slow guard takes slow steps
    lying     0 = on his feet ... 1 = flat on his back (the sleepy guard's nap)
    drowsy    he is about to drop off
    The board and the Guards screen both draw through here, so a guard looks
    and moves the same in the game as on his card.
    """
    scale = height / float(GUARD_HEIGHT)
    side = -1 if flip else 1                        # +1 = he faces right
    step = walked * FRAMES_PER_TILE
    swing = math.sin(step * math.pi)                # one swing for every walk drawing: left, right, left
    lying = max(0.0, min(1.0, lying))
    down = lying * lying * (3.0 - 2.0 * lying)      # eased, so he does not drop like a plank
    walking = moving and not stunned and down <= 0.0
    name = f"guard/walk{int(step) % 3}" if walking else "guard/walk0"
    lean = dx = dy = 0.0
    if stunned:
        name = f"guard/dazed{int(time * 8) % 3}"
    elif down > 0.0:
        name = ASLEEP
    elif walking:
        dy = -abs(swing) * 2.0
        if kind.key == "heavy":                     # he waddles: the whole of him rocks from foot to foot
            lean, dy = swing * 5.0, -abs(swing)
        elif kind.key == "slim":                    # he leans into the run
            lean = -side * (13.0 if chasing else 8.0)
        elif kind.key == "veteran":                 # thirty years of it: he does not bounce
            dy = 0.0
    if kind.key == "sleepy" and drowsy and not stunned and down <= 0.0:
        lean += math.sin(time * 3.2) * 7.0          # nodding off on his feet
    shiver = 0.0
    if kind.key == "nervous" and not stunned and not kit.reduced:
        # A small tremble that comes and goes, as a frightened man's does: about a
        # pixel either way in the game, a little more when he is chasing.  It does
        # not grow with the size of the picture, so his card does not rattle.
        wave = 0.5 + 0.5 * math.sin(time * 2.3)
        shiver = (1.6 if chasing else 1.0) * (0.35 + 0.65 * wave)
        dx += math.sin(time * 52.0) * shiver / scale

    plain = pose_picture(name, kind, flip, height)
    width, tall = plain.get_size()
    if down > 0.0:                                  # falls onto his back, away from the way he faces
        angle = side * 6 * round(15.0 * down)
        image = turned(name, kind, flip, height, angle)
        if down >= 1.0:                             # asleep: his belly rises and falls
            breath = int((math.sin(time * 2.2) * 0.5 + 0.5) * 3.99)
            image = kit.remember(("guard_asleep", kind.key, flip, height, breath), lambda: pygame.transform.smoothscale(
                image, (image.get_width(), int(image.get_height() * (1.0 + 0.025 * breath)))))
        turn = math.radians(angle)
        middle = (feet[0] - math.sin(turn) * tall / 2.0 + side * down * tall / 2.0,
                  feet[1] - math.cos(turn) * tall / 2.0 - down * (width / 2.0 + 7 * scale))
        box = image.get_rect(center=(middle[0], middle[1]))
        box.bottom = min(box.bottom, int(feet[1] - 4 * scale * down))    # clear of the blocks in front of him
    else:
        image = turned(name, kind, flip, height, lean)
        box = image.get_rect(midbottom=(feet[0] + dx * scale, feet[1] + dy * scale))

    if shadow:
        reach = (17 + 14 * down) * scale * max(1.0, kind.wide)
        pygame.draw.ellipse(surface, shadow, (feet[0] - reach, feet[1] - 6 * scale, reach * 2, 11 * scale))
    behind = -side                                  # the side his back is on
    if walking and kind.key == "slim":              # dust kicked up at his heels
        for puff in range(3):
            age = (step * 0.5 + puff / 3.0) % 1.0
            _cloud(surface, (feet[0] + behind * (12 + age * 26) * scale, feet[1] - (3 + age * 9) * scale),
                  (5.5 - age * 5.0) * scale)
        if chasing and not kit.reduced:             # and he is a blur
            for line in range(3):
                start = feet[0] + behind * (16 + line * 5) * scale
                y = feet[1] - (20 + line * 12) * scale
                pygame.draw.line(surface, kit.INK, (start, y), (start + behind * (14 + (line % 2) * 8) * scale, y),
                                 max(2, int(2 * scale)))
    surface.blit(image, box)

    if stunned or down > 0.0:
        pass
    elif kind.key == "heavy" and walking and chasing:        # out of breath
        for puff in range(2):
            age = (time * 1.4 + puff * 0.5) % 1.0
            _cloud(surface, (feet[0] + side * (20 + age * 16) * scale, box.top + (20 - age * 14) * scale),
                  (2.5 + age * 4.0) * scale)
        _drop(surface, (feet[0] + behind * 12 * scale, box.top + (10 + ((time * 1.3) % 1.0) * 16) * scale), 3 * scale)
    elif kind.key == "nervous":
        fall = (time * 0.9) % 1.0                            # one bead of sweat runs down his brow
        _drop(surface, (box.centerx - side * 13 * scale, box.top + (12 + fall * 14) * scale), 2.5 * scale)
        beat = 0 if kit.reduced else int(time * 3) % 2
        steady = pose_picture("guard/walk0", kind, flip, height).get_width()     # do not jump with every step
        for mark in (-1, 1):                                 # and a quiet comic "he is shaking" mark: ( )
            out = steady / 2.0 + (4 + beat) * scale         # measured from his standing width, so they
            arc = [(feet[0] + mark * out * math.cos(bend), box.centery + 8 * scale + tall * 0.22 * math.sin(bend))
                   for bend in (-0.5, -0.25, 0.0, 0.25, 0.5)]
            pygame.draw.lines(surface, kit.INK, False, arc, max(1, int(round(1.2 * scale))))
    elif kind.key == "veteran" and not kit.reduced and (time % 2.6) < 0.35:
        kit.star(surface, (box.centerx + side * 5 * scale, box.top + 30 * scale), 5 * scale, kit.WHITE)

    if kind.key == "sleepy" and not stunned:
        head = (box.centerx - side * tall * 0.36, box.top - 4 * scale) if down >= 0.6 else (box.centerx, box.top)
        letters = 3 if down >= 0.6 else (1 if drowsy else 0)
        for z in range(letters):                             # they float up from his head, growing
            rise = (time * 0.7 + z / 3.0) % 1.0
            kit.text(surface, "Z", int((11 + rise * 9) * max(1.0, scale * 0.8)), kit.CREAM,
                     (head[0] - side * rise * 10 * scale, max(BOARD_Y + 14, head[1] - rise * 30 * scale)),
                     family="comic", outline=kit.INK)
    return box


def mix(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


class Walker:
    """
    Where one figure is drawn.

    The rules move a guard a whole tile at once and then leave him standing:
    one step every 3 ticks on patrol, every 2 in a chase, fewer again for the
    heavy guard.  Drawn straight from that he jumps a tile, stops, jumps, and
    the game looks as if it is lagging.  A Walker is given the tiles as the
    guard steps on them and walks the same tiles at one even pace instead.

    It only draws.  The rules never read it: beams, catches and locks all use
    the guard's real tile, which the Walker reaches before his next step.
    """

    def __init__(self, tile):
        self.path = [tile]          # tiles still to walk; path[0] is the one it is leaving
        self.along = 0.0            # how far it is from path[0] to path[1], 0 to 1
        self.seen = tile            # the real tile, as last told
        self.walked = 0.0           # tiles walked so far (this picks the walk drawing)
        self.moving = False
        self.faces_right = None

    def remaining(self):
        return max(0.0, len(self.path) - 1 - self.along)

    def stand_on(self, tile):
        self.path, self.along, self.seen = [tile], 0.0, tile

    def follow(self, tile, is_floor=None):
        """Tell it the figure's real tile.  A jump (a vent, a new life) is not walked."""
        if tile == self.seen:
            return
        dx, dy = tile[0] - self.seen[0], tile[1] - self.seen[1]
        if abs(dx) + abs(dy) > 2:
            self.stand_on(tile)
            return
        if abs(dx) + abs(dy) == 2:                  # two steps in one tick: walk both
            if dx == 0 or dy == 0:
                corner = (self.seen[0] + dx // 2, self.seen[1] + dy // 2)
            else:
                corner = (tile[0], self.seen[1])
                if is_floor is not None and not is_floor(corner):
                    corner = (self.seen[0], tile[1])
            self.path.append(corner)
        self.path.append(tile)
        self.seen = tile
        if self.remaining() > 3.0:                  # far too far behind to walk it honestly
            self.stand_on(tile)

    def walk(self, tiles):
        """Walk up to 'tiles' further along the path."""
        moved = 0.0
        while tiles > 1e-9 and len(self.path) > 1:
            if self.path[1][0] != self.path[0][0]:
                self.faces_right = self.path[1][0] > self.path[0][0]
            step = min(tiles, 1.0 - self.along)
            self.along += step
            tiles -= step
            moved += step
            if self.along >= 1.0 - 1e-9:
                self.path.pop(0)
                self.along = 0.0
        self.walked += moved
        self.moving = moved > 1e-6 or self.remaining() > 0.02
        return moved

    def spot(self):
        if len(self.path) > 1:
            return mix(self.path[0], self.path[1], self.along)
        return (float(self.path[0][0]), float(self.path[0][1]))


class Board:
    def __init__(self, level, vault):
        self.level = level
        self.effects = []
        self.before = {}            # who stood where before the last tick
        self.facing = {}            # last left/right direction of each actor
        self.moving = {}
        self.walkers = {}           # a Walker for every guard
        self.spots = {}             # where each of them was drawn this frame (pixels)
        self.lying = {}             # how far each sleepy guard has lain down, 0 to 1
        self._alpha = None
        self._time = None
        self._held = 0.0
        self.floor = self._build_floor(vault)
        self.rows = [self._wall_pieces(vault, y) for y in range(ROWS)]
        self.light = None
        self.route_colour = kit.MINT    # the Lab's race gives every searcher its own colour

    # -- static layers --------------------------------------------------------------
    def _build_floor(self, vault):
        image = hires.Layer((BOARD_W, BOARD_H))
        for y in range(ROWS):
            for x in range(COLUMNS):
                self._draw_floor_tile(image, x, y, vault.is_restricted(x, y))
        self._draw_tape(image, vault)
        self._draw_wall_shadows(image, vault)
        for y in range(ROWS):
            for x in range(COLUMNS):
                if vault.grid[y][x] in (DOOR, LOCKED_DOOR, OPEN_DOOR):
                    self._draw_rail(image, vault, x, y)
        for pair in getattr(self.level, "vents", ()):          # grates in the floor
            for (vx, vy) in pair:
                grate = pygame.Rect(vx * TILE + 4, vy * TILE + 4, TILE - 8, TILE - 8)
                pygame.draw.rect(image, (44, 36, 56), grate, border_radius=6)
                for slat in range(4):
                    pygame.draw.rect(image, (112, 104, 128), (grate.x + 4, grate.y + 5 + slat * 7, grate.width - 8, 3),
                                     border_radius=2)
                pygame.draw.rect(image, kit.INK, grate, 3, border_radius=6)
        ex, ey = vault.exit_pos
        pad = pygame.Rect(ex * TILE + 3, ey * TILE + 3, TILE - 6, TILE - 6)
        pygame.draw.rect(image, (22, 70, 66), pad, border_radius=7)
        pygame.draw.rect(image, kit.INK, pad, 2, border_radius=7)
        kit.text(image, ">>>", 13, kit.MINT, (pad.centerx, pad.y + 10))
        kit.text(image, "EXIT", 12, kit.MINT, (pad.centerx, pad.y + 24))
        return image

    @staticmethod
    def _draw_floor_tile(image, x, y, restricted):
        """One tile: a fill, a darker seam along its top and left, a lighter line along the other two."""
        rect = pygame.Rect(x * TILE, y * TILE, TILE, TILE)
        warm = tile_noise(x, y) % 5
        if restricted:
            fill, light, seam = (RED_FILL[0], RED_FILL[1] + warm, RED_FILL[2]), RED_LIGHT, RED_SEAM
        else:
            fill = (FLOOR_FILL[0], FLOOR_FILL[1] + warm, FLOOR_FILL[2] + warm)
            light, seam = (FLOOR_LIGHT[0], FLOOR_LIGHT[1] + warm, FLOOR_LIGHT[2] + warm), FLOOR_SEAM
        image.fill(fill, rect)
        right, bottom = rect.right - 1, rect.bottom - 1
        pygame.draw.line(image, light, (rect.x, bottom), (right, bottom))
        pygame.draw.line(image, light, (right, rect.y), (right, bottom))
        pygame.draw.line(image, seam, rect.topleft, (right - 1, rect.y))
        pygame.draw.line(image, seam, rect.topleft, (rect.x, bottom - 1))
        if warm == 1 and not restricted:                        # a few tiles are a little worn
            for dx, dy in ((9, 16), (16, 12), (19, 21)):
                pygame.draw.ellipse(image, FLOOR_SPECK, (rect.x + dx, rect.y + dy, 5, 3))

    @staticmethod
    def _draw_tape(image, vault):
        """A dashed warning line where a restricted room meets ordinary floor."""
        def plain_floor(x, y):
            return 0 <= x < COLUMNS and 0 <= y < ROWS and vault.grid[y][x] != WALL and not vault.is_restricted(x, y)
        for y in range(ROWS):
            for x in range(COLUMNS):
                if vault.grid[y][x] == WALL or not vault.is_restricted(x, y):
                    continue
                left, top, right, bottom = x * TILE, y * TILE, x * TILE + TILE, y * TILE + TILE
                edges = (((x, y - 1), (left, top), (right, top)), ((x, y + 1), (left, bottom), (right, bottom)),
                         ((x - 1, y), (left, top), (left, bottom)), ((x + 1, y), (right, top), (right, bottom)))
                for neighbour, start, end in edges:
                    if not plain_floor(*neighbour):
                        continue
                    for dash in range(0, TILE, 10):             # 6 pixels of tape, 4 of gap
                        a = mix(start, end, dash / float(TILE))
                        b = mix(start, end, (dash + 6) / float(TILE))
                        pygame.draw.line(image, TAPE, a, b, 2)

    @staticmethod
    def _draw_wall_shadows(image, vault):
        """A soft shadow on the floor below and to the right of every wall: the room gets depth."""
        below = hires.Layer((TILE, SHADE_BELOW), pygame.SRCALPHA)
        for row in range(SHADE_BELOW):
            pygame.draw.line(below, (0, 0, 0, int(90 * (1 - row / float(SHADE_BELOW)) ** 2)), (0, row), (TILE, row))
        beside = hires.Layer((SHADE_BESIDE, TILE), pygame.SRCALPHA)
        for column in range(SHADE_BESIDE):
            pygame.draw.line(beside, (0, 0, 0, int(100 * (1 - column / float(SHADE_BESIDE)) ** 2)),
                             (column, 0), (column, TILE))
        for y in range(ROWS):
            for x in range(COLUMNS):
                if vault.grid[y][x] == WALL:
                    continue
                if y > 0 and vault.grid[y - 1][x] == WALL:
                    image.blit(below, (x * TILE, y * TILE))
                if x > 0 and vault.grid[y][x - 1] == WALL:
                    image.blit(beside, (x * TILE, y * TILE))

    @staticmethod
    def _door_is_sideways(vault, x, y):
        """True when the walls are left and right of the door (you walk up or down through it)."""
        return vault.grid[y][x - 1] == WALL and vault.grid[y][x + 1] == WALL

    def _draw_rail(self, image, vault, x, y):
        if self._door_is_sideways(vault, x, y):
            rail = pygame.Rect(x * TILE + 2, y * TILE + 13, TILE - 4, 14)
        else:
            rail = pygame.Rect(x * TILE + 13, y * TILE + 2, 14, TILE - 4)
        pygame.draw.rect(image, (52, 60, 110), rail, border_radius=5)
        pygame.draw.rect(image, kit.INK, rail, 2, border_radius=5)
        pygame.draw.circle(image, kit.YELLOW, rail.center, 3)

    def _wall_pieces(self, vault, y):
        """
        [(first column, picture)] for every unbroken run of walls in row y.

        The row is painted on a see-through strip and then cut into its runs of
        blocks; the gaps between them are never copied to the screen.  A piece
        has no half-see-through pixels (a block is solid, its cut corners are
        clear), so the clear parts are marked with one key colour instead.
        Pygame copies such a picture several times faster than one whose
        every pixel has to be mixed with what is behind it, and the walls are
        copied on every frame.
        """
        strip = self._build_row(vault, y)
        pieces, x = [], 0
        while x < COLUMNS:
            if vault.grid[y][x] != WALL:
                x += 1
                continue
            first = x
            while x < COLUMNS and vault.grid[y][x] == WALL:
                x += 1
            piece = hires.Layer(((x - first) * TILE, TILE + LIFT))
            piece.fill(CLEAR)
            piece.blit(strip, (0, 0), (first * TILE, 0, (x - first) * TILE, TILE + LIFT))
            piece.set_colorkey(CLEAR, pygame.RLEACCEL)
            pieces.append((first, piece))
        return pieces

    def _blit_row(self, surface, y, left, top):
        """Copy the wall blocks of row y to the surface whose board starts at (left, top)."""
        for first, piece in self.rows[y]:
            surface.blit(piece, (left + first * TILE, top + y * TILE - LIFT))

    def _build_row(self, vault, y):
        strip = hires.Layer((BOARD_W, TILE + LIFT), pygame.SRCALPHA)
        for x in range(COLUMNS):
            if vault.grid[y][x] == WALL:
                self._draw_block(strip, x, y, self.level.wall_paint(x, y))
        return strip

    @staticmethod
    def _draw_block(strip, x, y, paint):
        """
        One wall block: a slab seen from a little above.  A dark rim, the front
        face, and on top of it the lit top face (the lid) with a line of shine.
        The outer frame is navy with two rivets, and every fourth block carries
        a brass plate; inside the vault some blocks have a diamond pressed in.
        """
        rim, front, top, lit, shine = PAINTS[paint]
        left = x * TILE
        block = pygame.Rect(left, 0, TILE, TILE + LIFT)
        pygame.draw.rect(strip, rim, block, border_radius=6)
        pygame.draw.rect(strip, front, block.inflate(-3, -3), border_radius=6)
        lid = pygame.Rect(left + 1, 1, TILE - 2, TILE - 2)
        pygame.draw.rect(strip, lit, lid, border_radius=6)
        pygame.draw.rect(strip, top, lid.inflate(-4, -4).move(0, 1), border_radius=6)
        pygame.draw.line(strip, shine, (left + 7, 3), (left + 23, 3), 2)
        middle = lid.centery
        if paint == "frame":
            for rivet in (8, 31):
                pygame.draw.circle(strip, rim, (left + rivet, middle), 2)
            if (x + y) % 4 == 1:
                pygame.draw.rect(strip, rim, (left + 11, middle - 8, 18, 15), border_radius=3)
                pygame.draw.rect(strip, PLATE, (left + 14, middle - 5, 12, 8), border_radius=2)
        elif (x * 5 + y) % 7 == 0:
            pygame.draw.polygon(strip, lit, [(left + 13, middle), (left + 20, middle - 7),
                                             (left + 27, middle), (left + 20, middle + 7)])
        groove = TILE + LIFT - 5                                # a line across the front face
        pygame.draw.line(strip, rim, (left + 7, groove), (left + 32, groove))

    def still(self):
        """The empty vault (floor and walls, nobody in it) as one picture: for thumbnails and previews."""
        image = self.floor.copy()
        for y in range(ROWS):
            self._blit_row(image, y, 0, 0)
        return image

    # -- movement between ticks -------------------------------------------------------
    def snap(self, game):
        """Call just before game.step(): remembers where everybody stands."""
        self.before = {"thief": game.thief.position}
        for index, guard in enumerate(game.security.guards):
            self.before[("guard", index)] = guard.position

    def _place(self, who, now, alpha):
        old = self.before.get(who, now)
        if abs(old[0] - now[0]) + abs(old[1] - now[1]) > 2:
            old = now
        self.moving[who] = old != now
        if now[0] != old[0]:
            self.facing[who] = now[0] > old[0]
        spot = mix(old, now, min(1.0, alpha))
        return (BOARD_X + spot[0] * TILE + TILE // 2, BOARD_Y + spot[1] * TILE + TILE - 3)

    def _clock(self, alpha, time):
        """
        How much time has passed since the last picture: (ticks, seconds, paused).
        'alpha' runs from 0 to 1 inside a tick and starts again at the next, so the
        ticks can be counted here without the screen having to report them.
        """
        last, self._alpha = self._alpha, alpha
        seconds = 0.0 if self._time is None else max(0.0, min(0.1, time - self._time))
        self._time = time
        self._held = self._held + seconds if alpha >= 1.0 else 0.0
        if last is None:
            return 0.0, seconds, False
        ticks = alpha - last if alpha >= last else (1.0 - last) + alpha
        return ticks, seconds, self._held > PAUSED_AFTER

    def _walk(self, who, now, period, passed, is_floor=None, hurry=False, hold=False):
        """Move this figure's Walker on and return where to draw its feet."""
        ticks, seconds, paused = passed
        walker = self.walkers.get(who)
        if walker is None:
            walker = self.walkers[who] = Walker(now)
        walker.follow(now, is_floor)
        behind = walker.remaining()
        pace = ticks / max(0.5, period)
        if behind > CATCH_UP_AFTER:
            pace *= 1.0 + (behind - CATCH_UP_AFTER) * 1.5
        if hurry or paused:
            pace = max(pace, seconds * SETTLE_SPEED)
        walker.walk(0.0 if hold else pace)
        self.moving[who] = walker.moving
        if walker.faces_right is not None:
            self.facing[who] = walker.faces_right
        x, y = walker.spot()
        self.spots[who] = (int(round(BOARD_X + x * TILE + TILE // 2)), int(round(BOARD_Y + y * TILE + TILE - 3)))
        return self.spots[who]

    def _feet(self, who, now):
        """Where this figure was drawn this frame (its real tile if it has not been drawn yet)."""
        return self.spots.get(who) or (BOARD_X + now[0] * TILE + TILE // 2, BOARD_Y + now[1] * TILE + TILE - 3)

    @staticmethod
    def _guard_period(game, index, guard):
        """How many ticks this guard takes for one tile right now: the original rules, then his kind."""
        if guard.mode in (MODE_CHASE, MODE_RETURN):
            period = guard_rules.GUARD_CHASE_INTERVAL
        elif getattr(game, "alert_level", 0) > 0:
            period = guard_rules.GUARD_ALERT_PATROL_INTERVAL
        else:
            period = guard_rules.GUARD_PATROL_INTERVAL
        kind = game.security.kind(index)
        if kind.rest_every > 1:                     # the heavy guard sits out one tick in three
            period *= kind.rest_every / (kind.rest_every - 1.0)
        elif kind.extra_every:                      # the runner gets an extra turn
            period *= kind.extra_every / (kind.extra_every + 1.0)
        return float(period)

    # -- effects ------------------------------------------------------------------------
    def say(self, words, tile, colour=kit.YELLOW, size=26):
        self.effects.append({"kind": "word", "text": words, "at": centre(tile), "age": 0.0,
                             "life": 1.0, "colour": colour, "size": size})

    def ring(self, tile, colour, reach=220, life=0.7):
        self.effects.append({"kind": "ring", "at": centre(tile), "age": 0.0, "life": life,
                             "colour": colour, "reach": reach})

    def burst(self, tile, colour, count=10):
        rng = random.Random()
        for _spark in range(count):
            angle = rng.uniform(0, math.tau)
            self.effects.append({"kind": "spark", "at": centre(tile), "age": 0.0, "life": 0.5,
                                 "colour": colour, "angle": angle, "speed": rng.uniform(40, 120)})

    def throw(self, art, start, end, word):
        self.effects.append({"kind": "throw", "art": art, "from": centre(start), "to": centre(end),
                             "age": 0.0, "life": 0.22, "word": word, "tile": end})

    def run_mouse(self, start, end):
        self.effects.append({"kind": "throw", "art": "props/mouse", "from": centre(start),
                             "to": centre(end), "age": 0.0, "life": 0.9, "word": "SQUEAK!", "tile": end})

    def flash(self, colour, life=0.35):
        if kit.reduced:
            return
        self.effects.append({"kind": "flash", "age": 0.0, "life": life, "colour": colour})

    def show(self, effect, thief_key):
        """Turn one entry of HeistGame.effects into pictures."""
        kind = effect["kind"]
        if kind == "move":
            art, word = SHOT_ART.get(thief_key, SHOT_ART["faiq"])
            for target in effect["targets"]:
                self.throw(art, effect["from"], target, word)
        elif kind == "mouse_run":
            self.run_mouse(effect["from"], effect["to"])
        elif kind == "smoke":
            self.say("KHAK KHAK!", effect["at"], kit.CREAM)
        elif kind == "jammer":
            self.ring(effect["at"], kit.BLUE, 520, 1.0)
            self.say("CAMERAS OFFLINE", effect["at"], kit.BLUE, 22)
        elif kind == "emp":
            self.ring(effect["at"], kit.BLUE, 700, 0.9)
            self.ring(effect["at"], kit.WHITE, 500, 0.7)
            self.flash((180, 220, 255), 0.25)
            self.say("SYSTEM FREEZE", effect["at"], kit.BLUE, 22)
        elif kind == "drink":
            self.burst(effect["at"], kit.GREEN, 14)
            self.say("+45", effect["at"], kit.GREEN)
        elif kind == "id":
            self.ring(effect["at"], kit.GREEN, 420, 0.8)
            self.say("ACCESS GRANTED", effect["at"], kit.GREEN, 22)
        elif kind == "uv":
            self.ring(effect["at"], kit.PURPLE, 420, 0.8)
            self.say("UV ON", effect["at"], kit.PURPLE, 22)
        elif kind == "decoy":
            self.ring(effect["at"], kit.BLUE, 300, 0.6)
            self.say("OVER HERE!", effect["at"], kit.BLUE)
        elif kind == "vent":
            for end in (effect["from"], effect["to"]):
                self.burst(end, kit.CREAM, 10)
                self.ring(end, kit.CREAM, 70, 0.4)
            self.say("WHOOSH!", effect["to"], kit.CREAM)
        elif kind == "backup":
            self.ring(effect["at"], kit.PINK, 360, 0.7)
            self.say("BACKUP! BACKUP!", effect["at"], kit.PINK, 22)
        elif kind == "pin_open":
            self.burst(effect["at"], kit.YELLOW, 16)
            self.say("CRACKED!", effect["at"], kit.GREEN)
        elif kind == "pin_wrong":
            self.say("WRONG!", effect["at"], kit.RED)

    def update(self, dt):
        current, self.effects = self.effects, []
        for effect in current:
            effect["age"] += dt
            if effect["age"] < effect["life"]:
                self.effects.append(effect)
            elif effect["kind"] == "throw":         # it landed
                self.say(effect["word"], effect["tile"], kit.YELLOW)
                self.burst(effect["tile"], kit.YELLOW, 8)

    # -- drawing --------------------------------------------------------------------------
    def draw(self, surface, game, alpha, time, route=None, cursor=None, power_cut=0.0, overlay=None):
        """
        route      the tiles of a planned path (GlassBrain, a searcher in the Lab).  Only
                   the path is drawn: the tiles a search looked at on the way are not,
                   so nobody mistakes them for places to walk.
        power_cut  0 = lights on ... 1 = a power cut in full darkness.
        """
        darkness = 1.0 if self.level.dark else power_cut
        surface.blit(self.floor, (BOARD_X, BOARD_Y))
        self._draw_locks(surface, game, time)
        self._draw_beams(surface, game, time)
        if overlay is not None:
            overlay(surface)                        # the risk heat map, under the people
        if darkness < 0.02 and route:
            self._draw_route(surface, route, time)
        if cursor is not None:
            rect = pygame.Rect(BOARD_X + cursor[0] * TILE, BOARD_Y + cursor[1] * TILE, TILE, TILE)
            pygame.draw.rect(surface, kit.WHITE, rect.inflate(-4, -4), 2, border_radius=8)
        self._draw_items(surface, game, time)
        people = self._people(game, alpha, time)
        for y in range(ROWS):
            self._blit_row(surface, y, BOARD_X, BOARD_Y)
            for row, draw in people:
                if row == y:
                    draw(surface)
        self._draw_smoke(surface, game, time)
        if game.security.smoke is not None:         # keep "you are here" readable inside the cloud
            self._marker(surface, self._place("thief", game.thief.position, alpha), time)
        if darkness >= 0.02:
            self._draw_darkness(surface, game, alpha, darkness, spotlight=self.level.dark)
            if route:                               # A* does not need the lights on
                self._draw_route(surface, route, time)
        self._draw_uv(surface, game, time)
        self._draw_effects(surface)

    def _draw_locks(self, surface, game, time):
        """Red = needs the key.  Orange with a countdown = shut by security, opens by itself."""
        for (x, y) in game.vault.locked_doors:
            rect = pygame.Rect(BOARD_X + x * TILE + 2, BOARD_Y + y * TILE + 2, TILE - 4, TILE - 4)
            ticks = game.relocked_doors.get((x, y), 0)
            pygame.draw.rect(surface, kit.INK, rect.move(0, 3), border_radius=8)
            pygame.draw.rect(surface, kit.ORANGE if ticks else kit.RED, rect, border_radius=8)
            pygame.draw.rect(surface, kit.INK, rect, 2, border_radius=8)
            if ticks:
                kit.text(surface, f"{ticks / 8.0:.1f}", 15, kit.INK, rect.center, family="comic")
                kit.text(surface, "LOCKDOWN", 11, kit.ORANGE, (rect.centerx, rect.y - 6), outline=kit.INK)
            else:
                lock = kit.picture("props/padlock", 22)
                surface.blit(lock, lock.get_rect(center=rect.center))
                if self.level.pin and tuple(self.level.pin["door"]) == (x, y):
                    kit.text(surface, "PIN", 11, kit.CREAM, (rect.centerx, rect.y - 6), outline=kit.INK)
        for (x, y), ticks in game.door_cooldowns.items():      # just reopened: cannot be shut yet
            cx, cy = centre((x, y))
            share = ticks / 40.0
            pygame.draw.arc(surface, kit.GREEN, (cx - 15, cy - 15, 30, 30), 0, math.tau * share, 4)

    def _draw_uv(self, surface, game, time):
        """
        The UV torch: every red lock it lights glows purple and the answer that
        lock is waiting for is written over it.  Drawn after the darkness, so it
        can be read on the Blackout job and in a power cut too.
        """
        answers = getattr(game, "uv_answers", dict)()           # the Lab's games have no torch
        for (x, y), answer in answers.items():
            cx, cy = centre((x, y))
            width = 3 if kit.reduced else 3 + int(1.5 + 1.5 * math.sin(time * 6))
            pygame.draw.rect(surface, kit.PURPLE, (cx - TILE // 2 - 3, cy - TILE // 2 - 3, TILE + 6, TILE + 6),
                             width, border_radius=11)
            above = y > 1                                       # a lock in the top rows: write below it
            middle = (cx, cy - TILE + 2 if above else cy + TILE + 2)
            plate = kit.text(None, answer, 24, kit.WHITE, middle, family="comic").inflate(20, 8)
            kit.panel(surface, plate, (62, 30, 110), radius=9, drop=3, width=3)
            kit.text(surface, answer, 24, (228, 200, 255), plate.center, family="comic")
            kit.text(surface, "UV", 11, kit.PURPLE, (plate.centerx, plate.y - 7 if above else plate.bottom + 11),
                     outline=kit.INK)

    def _draw_beams(self, surface, game, time):
        """
        What every camera and guard sees: a bright fill with a brighter rim.

        The tiles are painted on a see-through layer first, so two beams that
        overlap are not twice as bright.  Every lit tile is painted completely
        and then only those tiles are copied to the screen: copying the whole
        see-through layer every frame was one of the slowest things on the board.
        """
        veil = kit.remember("beam_layer", lambda: hires.Layer((BOARD_W, BOARD_H), pygame.SRCALPHA))
        pulse = 0 if kit.reduced else int(14 * math.sin(time * 5))
        groups = [(BEAM_CAMERA, camera.visible_tiles) for camera in game.security.cameras]
        groups += [(BEAM_CHASE if guard.mode == MODE_CHASE else BEAM_GUARD, guard.visible_tiles)
                   for guard in game.security.guards]
        lit = set()
        for colour, tiles in groups:
            fill = colour + (150 + pulse,)
            for (x, y) in tiles:
                veil.fill(fill, (x * TILE, y * TILE, TILE, TILE))
            lit |= tiles
        edge = 3                                            # the rim is this many pixels wide
        for colour, tiles in groups:
            rim = tuple(min(255, part + 45) for part in colour) + (255,)
            for (x, y) in tiles:
                left, top = x * TILE, y * TILE
                if (x, y - 1) not in tiles:
                    veil.fill(rim, (left, top, TILE, edge))
                if (x, y + 1) not in tiles:
                    veil.fill(rim, (left, top + TILE - edge, TILE, edge))
                if (x - 1, y) not in tiles:
                    veil.fill(rim, (left, top, edge, TILE))
                if (x + 1, y) not in tiles:
                    veil.fill(rim, (left + TILE - edge, top, edge, TILE))
        for (x, y) in lit:
            if 0 <= x < COLUMNS and 0 <= y < ROWS:
                tile = (x * TILE, y * TILE, TILE, TILE)
                surface.blit(veil, (BOARD_X + tile[0], BOARD_Y + tile[1]), tile)

    def _draw_route(self, surface, route, time):
        points = [centre(tile) for tile in route]
        for index in range(len(points) - 1):
            a, b = points[index], points[index + 1]
            for dash in range(4):
                t = ((dash + (time * 3) % 1) / 4)
                x, y = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
                pygame.draw.circle(surface, kit.INK, (x, y), 5)
                pygame.draw.circle(surface, self.route_colour, (x, y), 3)
        if points:
            pygame.draw.circle(surface, self.route_colour, points[-1], 15 + int(3 * math.sin(time * 6)), 3)

    def _draw_items(self, surface, game, time):
        for (x, y), kind in game.vault.items.items():
            image = kit.picture(ITEM_ART[kind], 30)
            cx, cy = centre((x, y))
            bob = int(3 * math.sin(time * 3 + x))
            pygame.draw.ellipse(surface, (150, 96, 70), (cx - 11, cy + 11, 22, 7))
            surface.blit(image, image.get_rect(center=(cx, cy - 2 + bob)))
        if game.thief.has_loot:
            ex, ey = centre(game.vault.exit_pos)
            pygame.draw.circle(surface, kit.MINT, (ex, ey), 22 + int(4 * math.sin(time * 5)), 3)

    def _people(self, game, alpha, time):
        people = []
        key = game.character.key
        frame = int(time * 10) % 3
        passed = self._clock(alpha, time)
        is_floor = lambda tile: game.vault.is_walkable(*tile)
        for index, camera in enumerate(game.security.cameras):
            people.append((camera.y, self._camera_drawer(game, camera)))
        for index, guard in enumerate(game.security.guards):
            who = ("guard", index)
            out = game.security.is_stunned(index) or game.security.is_napping(index)
            feet = self._walk(who, guard.position, self._guard_period(game, index, guard), passed, is_floor,
                              hurry=out, hold=self.lying.get(who, 0.0) > 0.5 and not out)
            asleep = game.security.is_napping(index) and self.walkers[who].remaining() < 0.05
            change = passed[1] / LIE_DOWN_TIME
            self.lying[who] = max(0.0, min(1.0, self.lying.get(who, 0.0) + (change if asleep else -change)))
            people.append((self._row(feet), self._guard_drawer(game, index, guard, feet, time)))
        if game.decoy is not None:
            people.append((game.decoy[0][1], self._decoy_drawer(key, game.decoy, time)))
        feet = self._place("thief", game.thief.position, alpha)
        people.append((game.thief.y, self._thief_drawer(game, key, feet, frame, time)))
        return people

    @staticmethod
    def _row(feet):
        """The row a figure is drawn with: while it is between two rows, the lower one."""
        return max(0, min(ROWS - 1, int(math.ceil((feet[1] - BOARD_Y - TILE + 3) / float(TILE) - 0.05))))

    def _thief_drawer(self, game, key, feet, frame, time):
        moving = self.moving.get("thief", False)
        flip = not self.facing.get("thief", True)
        image = kit.picture(f"crew/{key}_walk{frame if moving else 1}", THIEF_HEIGHT, flip)
        blink = game.grace > 0 and int(time * 12) % 2 == 0

        def draw(surface):
            pygame.draw.ellipse(surface, (120, 76, 60), (feet[0] - 15, feet[1] - 6, 30, 10))
            if not blink:
                surface.blit(image, image.get_rect(midbottom=(feet[0], feet[1] + (0 if moving else int(math.sin(time * 4) * 1.5)))))
            self._marker(surface, feet, time)
        return draw

    @staticmethod
    def _marker(surface, feet, time):
        """The white arrow above the thief: "this one is you"."""
        tip = (feet[0], feet[1] - THIEF_HEIGHT - 8 + int(math.sin(time * 5) * 2))
        pygame.draw.polygon(surface, kit.INK, [(tip[0] - 8, tip[1] - 9), (tip[0] + 8, tip[1] - 9), (tip[0], tip[1] + 3)])
        pygame.draw.polygon(surface, kit.WHITE, [(tip[0] - 5, tip[1] - 7), (tip[0] + 5, tip[1] - 7), (tip[0], tip[1])])

    def _decoy_drawer(self, key, decoy, time):
        """The hologram: a flickering blue copy of the thief."""
        def build():
            ghost = kit.picture(f"crew/{key}_walk1", THIEF_HEIGHT).copy()
            ghost.fill((110, 220, 255, 190), special_flags=pygame.BLEND_RGBA_MULT)
            return ghost
        image = kit.remember(("decoy", key), build)
        cx, cy = centre(decoy[0])

        def draw(surface):
            if int(time * 18) % 5:
                surface.blit(image, image.get_rect(midbottom=(cx, cy + TILE // 2 - 3)))
            pygame.draw.ellipse(surface, kit.BLUE, (cx - 18, cy + 8, 36, 12), 3)
        return draw

    def _guard_drawer(self, game, index, guard, feet, time):
        who = ("guard", index)
        security = game.security
        stunned = security.is_stunned(index)
        kind = security.kind(index)
        walker = self.walkers[who]
        lying = self.lying.get(who, 0.0)
        to_nap = getattr(security, "ticks_to_nap", lambda _index: None)(index)
        drowsy = to_nap is not None and 0 < to_nap <= DROWSY_TICKS
        flip = not self.facing.get(who, guard.facing[0] >= 0)
        chasing = guard.mode == MODE_CHASE

        def draw(surface):
            box = draw_guard(surface, feet, kind, time, walker.walked, walker.moving, flip, GUARD_HEIGHT,
                             lying, drowsy, chasing, stunned)
            top = (box.centerx, box.top - 10)
            if kind.key != "regular":            # a badge says which sort of guard this is
                spot = (box.right - 2, box.top + 2) if lying > 0.5 else (box.centerx + 20, box.top + 6)
                pygame.draw.circle(surface, kit.INK, spot, 10)
                pygame.draw.circle(surface, kind.colour, spot, 8)
                kit.text(surface, kind.badge, 12, kit.INK, spot)
            if lying > 0.0:
                pass                             # asleep: the Z's say it
            elif stunned:
                for spin in range(3):
                    angle = time * 6 + spin * math.tau / 3
                    kit.star(surface, (top[0] + math.cos(angle) * 14, top[1] + 8 + math.sin(angle) * 5), 6, kit.YELLOW)
                seconds = security.stun[index] / 8.0
                kit.text(surface, f"{seconds:.1f}s", 14, kit.CREAM, (top[0], top[1] - 10), outline=kit.INK)
            elif chasing:
                kit.text(surface, "!", 30, kit.RED, (top[0], top[1] + int(math.sin(time * 14) * 2)), family="comic", outline=kit.INK)
            elif guard.mode == MODE_RETURN:
                kit.text(surface, "?", 24, kit.CREAM, top, family="comic", outline=kit.INK)
        return draw

    def _camera_drawer(self, game, camera):
        jammed = game.security.jam > 0
        fx, fy = camera.facing
        image = kit.picture("props/camera", 30, flip=fx > 0)
        if fy:
            image = kit.remember(("camera_turn", fy), lambda: pygame.transform.rotate(
                kit.picture("props/camera", 30), 90 if fy > 0 else -90))
        cx, cy = centre(camera.position)

        def draw(surface):
            surface.blit(image, image.get_rect(center=(cx, cy - 6)))
            if jammed:
                pygame.draw.line(surface, kit.RED, (cx - 12, cy - 18), (cx + 12, cy + 6), 5)
                pygame.draw.line(surface, kit.RED, (cx + 12, cy - 18), (cx - 12, cy + 6), 5)
        return draw

    def _draw_smoke(self, surface, game, time):
        smoke = game.security.smoke
        if smoke is None:
            return
        (sx, sy), radius, ticks = smoke
        puff = kit.remember("smoke_puff", lambda: self._puff())
        fade = min(1.0, ticks / 6.0)
        rng = random.Random(7)
        for _cloud in range(26):
            dx, dy = rng.uniform(-radius - 0.3, radius + 0.3), rng.uniform(-radius - 0.3, radius + 0.3)
            wobble = math.sin(time * 2 + dx * 3) * 5
            cx, cy = centre((sx, sy))
            puff.set_alpha(int(125 * fade))
            surface.blit(puff, puff.get_rect(center=(cx + dx * TILE + wobble, cy + dy * TILE - wobble)))

    @staticmethod
    def _puff():
        image = hires.Layer((76, 76), pygame.SRCALPHA)
        pygame.draw.circle(image, (60, 40, 70), (38, 38), 37)
        pygame.draw.circle(image, (236, 226, 232), (38, 38), 34)
        pygame.draw.circle(image, (255, 250, 252), (30, 30), 18)
        return image

    @staticmethod
    def _lamp(radius):
        """A round patch of light that is cut out of the darkness."""
        def build():
            lamp = hires.Layer((radius * 2, radius * 2), pygame.SRCALPHA)
            for ring in range(radius, 0, -3):
                level = int(250 * (1 - ring / float(radius)) ** 0.7)
                pygame.draw.circle(lamp, (0, 0, 0, level), (radius, radius), ring)
            return lamp
        return kit.remember(("lamp", radius), build)

    def _draw_darkness(self, surface, game, alpha, amount, spotlight):
        """
        Cover the vault in darkness and cut the lights out of it.

        spotlight=True   the Blackout job: the thief carries a light
        spotlight=False  a power cut: the thief sees only itself, the guards
                         with a little floor around them, the cameras, and
                         whatever their beams fall on
        'amount' fades the darkness in and out (0 = lights on, 1 = pitch dark).
        """
        dark = kit.remember("dark_layer", lambda: hires.Layer((BOARD_W, BOARD_H), pygame.SRCALPHA))
        dark.fill((8, 6, 22, int(253 * amount)))

        def light(feet, radius, lift=20):
            lamp = self._lamp(radius)
            dark.blit(lamp, (feet[0] - BOARD_X - radius, feet[1] - BOARD_Y - radius - lift),
                      special_flags=pygame.BLEND_RGBA_SUB)

        light(self._place("thief", game.thief.position, alpha), 180 if spotlight else THIEF_GLOW)
        lit = set()
        for watcher in list(game.security.cameras) + list(game.security.guards):
            lit |= watcher.visible_tiles
        for (x, y) in lit:
            dark.fill((0, 0, 0, 205), (x * TILE, y * TILE, TILE, TILE), special_flags=pygame.BLEND_RGBA_SUB)
        for index, guard in enumerate(game.security.guards):
            light(self._feet(("guard", index), guard.position), GUARD_GLOW)
        for camera in game.security.cameras:
            light(centre(camera.position), CAMERA_GLOW, lift=6)
        if spotlight:
            ex, ey = game.vault.exit_pos
            dark.fill((0, 0, 0, 120), (ex * TILE, ey * TILE, TILE, TILE), special_flags=pygame.BLEND_RGBA_SUB)
        surface.blit(dark, (BOARD_X, BOARD_Y))

    def _draw_effects(self, surface):
        written = []                    # where this frame's shouted words are, so that two never share a spot
        for effect in self.effects:
            t = effect["age"] / effect["life"]
            kind = effect["kind"]
            if kind == "word":
                x, y = effect["at"]
                grow = min(1.0, t * 6)
                size = int(effect["size"] * (0.6 + 0.4 * grow))
                half = kit.font(size, "comic").size(effect["text"])[0] // 2 + 8
                # Kept on the board (not over the side panels) and under the row of timers at its top.
                x = max(BOARD_X + half, min(BOARD_X + BOARD_W - half, x))
                y = max(BOARD_Y + 58, y - 34 - t * 26)
                box = kit.text(None, effect["text"], size, effect["colour"], (x, y), family="comic", outline=kit.INK)
                step = 0                # two shouts at once (SPOTTED! and a gadget): the later one moves down a line
                while step < 6 and any(box.colliderect(other) for other in written):
                    box.y += box.height
                    step += 1
                written.append(box)
                kit.text(surface, effect["text"], size, effect["colour"], box.center, family="comic", outline=kit.INK)
            elif kind == "ring":
                radius = int(effect["reach"] * t) + 6
                pygame.draw.circle(surface, effect["colour"], effect["at"], radius, max(1, int(6 * (1 - t))))
            elif kind == "spark":
                x = effect["at"][0] + math.cos(effect["angle"]) * effect["speed"] * t
                y = effect["at"][1] + math.sin(effect["angle"]) * effect["speed"] * t
                kit.star(surface, (x, y), max(2, int(7 * (1 - t))), effect["colour"])
            elif kind == "throw":
                x, y = mix(effect["from"], effect["to"], t)
                image = kit.picture(effect["art"], 26)
                surface.blit(image, image.get_rect(center=(x, y - 14 - math.sin(t * math.pi) * 18)))
            elif kind == "flash":
                veil = kit.remember("flash_layer", lambda: hires.Layer((BOARD_W, BOARD_H)))
                veil.fill(effect["colour"])
                veil.set_alpha(int(170 * (1 - t)))
                surface.blit(veil, (BOARD_X, BOARD_Y))
