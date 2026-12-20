"""
sprites.py - The cast and the props, drawn by code.

Nothing is loaded from image files.  Each picture is painted four times larger
than needed and then shrunk, which gives smooth edges.  Finished pictures are
remembered, so each one is painted only once.

    thief(facing, frame, carrying)     "Cache": hooded, with a cyan visor
    guard(facing, frame, chasing)      uniformed, amber trim (red when chasing)
    camera(angle, alert)               a ceiling camera seen from above
    item(kind)                         key, gold, gem, energy
"""

import math

import pygame

from gui.theme import COLORS

SCALE = 4                           # painted this many times larger, then shrunk
CHARACTER_SIZE = (48, 64)           # a character picture; the feet are at FEET
FEET = (24, 56)
ITEM_SIZE = 40

_cache = {}

# -- palette ---------------------------------------------------------------
SUIT = (34, 50, 84)
SUIT_LIGHT = (52, 76, 122)
SUIT_DARK = (22, 32, 56)
HOOD = (28, 42, 72)
FACE_SHADOW = (8, 11, 20)
VISOR = COLORS["accent"]
SACK = (128, 92, 44)

UNIFORM = (66, 82, 118)
UNIFORM_DARK = (42, 53, 80)
UNIFORM_LIGHT = (88, 106, 146)
TROUSERS = (28, 33, 50)
SKIN = (226, 184, 146)
CAP = (26, 32, 50)
AMBER = COLORS["orange"]
RED = COLORS["red"]


class Canvas:
    """A drawing board in small units; everything is painted SCALE times larger."""

    def __init__(self, width, height):
        self.size = (width, height)
        self.surface = pygame.Surface((width * SCALE, height * SCALE), pygame.SRCALPHA)

    def rect(self, color, x, y, w, h, radius=0):
        pygame.draw.rect(self.surface, color,
                         (round(x * SCALE), round(y * SCALE), round(w * SCALE), round(h * SCALE)),
                         border_radius=round(radius * SCALE))

    def circle(self, color, x, y, radius, width=0):
        pygame.draw.circle(self.surface, color, (round(x * SCALE), round(y * SCALE)),
                           round(radius * SCALE), round(width * SCALE))

    def ellipse(self, color, x, y, w, h):
        pygame.draw.ellipse(self.surface, color,
                            (round(x * SCALE), round(y * SCALE), round(w * SCALE), round(h * SCALE)))

    def poly(self, color, points):
        pygame.draw.polygon(self.surface, color,
                            [(round(x * SCALE), round(y * SCALE)) for x, y in points])

    def line(self, color, start, end, width=1.0):
        pygame.draw.line(self.surface, color,
                         (round(start[0] * SCALE), round(start[1] * SCALE)),
                         (round(end[0] * SCALE), round(end[1] * SCALE)), max(1, round(width * SCALE)))

    def flipped(self):
        self.surface = pygame.transform.flip(self.surface, True, False)
        return self

    def done(self, size=None):
        return pygame.transform.smoothscale(self.surface, size or self.size)


def _remember(key, build):
    picture = _cache.get(key)
    if picture is None:
        picture = build()
        _cache[key] = picture
    return picture


def clear_cache():
    _cache.clear()


def direction_name(facing):
    """(dx, dy) -> 'right', 'left', 'up' or 'down'."""
    dx, dy = facing
    if abs(dx) > abs(dy):
        return "right" if dx > 0 else "left"
    return "down" if dy >= 0 else "up"


def _leg_lengths(frame):
    """Two leg lengths for a four-frame walk (frame 0 and 2 are standing)."""
    return {0: (11, 11), 1: (8, 11), 2: (11, 11), 3: (11, 8)}[frame % 4]


def _swing(frame):
    return {0: 0, 1: 2, 2: 0, 3: -2}[frame % 4]


# ---------------------------------------------------------------------------
# The thief
# ---------------------------------------------------------------------------
def _paint_thief(direction, frame, carrying):
    c = Canvas(*CHARACTER_SIZE)
    left_leg, right_leg = _leg_lengths(frame)
    swing = _swing(frame)
    bob = 1 if frame % 2 else 0

    if direction in ("down", "up"):
        c.rect(SUIT_DARK, 17, 44, 6, left_leg, 2)
        c.rect(SUIT_DARK, 25, 44, 6, right_leg, 2)
        if carrying and direction == "down":                    # the sack peeks over a shoulder
            c.circle(SACK, 36, 28 + bob, 7)
            c.circle((170, 126, 60), 34.5, 26 + bob, 2.6)
            c.circle(COLORS["gold"], 38, 24 + bob, 1.6)
        c.rect(SUIT_DARK, 9, 29 + bob + swing, 6, 14, 3)         # arms
        c.rect(SUIT_DARK, 33, 29 + bob - swing, 6, 14, 3)
        c.rect(SUIT, 13, 27 + bob, 22, 20, 6)                    # body
        c.rect(SUIT_LIGHT, 14.5, 28.5 + bob, 6, 13, 3)
        c.rect(SUIT_DARK, 13, 41 + bob, 22, 3)
        if direction == "down":
            c.rect(VISOR, 22, 41 + bob, 4, 3, 1)
        else:
            if carrying:
                c.circle(SACK, 24, 35 + bob, 9)
                c.circle((170, 126, 60), 21, 32 + bob, 3.2)
                c.rect((92, 64, 28), 20, 25 + bob, 8, 3, 1)
                c.circle(COLORS["gold"], 27, 30 + bob, 1.7)
            else:
                c.rect(SUIT_DARK, 16, 29 + bob, 16, 14, 4)       # backpack
                c.rect((30, 44, 76), 18, 31 + bob, 12, 3, 1)
                c.rect(VISOR, 23, 37 + bob, 2, 2)
        c.circle(HOOD, 24, 17 + bob, 11.5)                       # hood
        c.poly(HOOD, [(19, 8 + bob), (29, 8 + bob), (24, 3.5 + bob)])
        c.circle((40, 58, 96), 19.5, 12.5 + bob, 4.2)
        if direction == "down":
            c.ellipse(FACE_SHADOW, 15.5, 11 + bob, 17, 13.5)
            c.rect(VISOR, 16.5, 15 + bob, 15, 5, 2.5)
            c.rect((225, 250, 255), 18.5, 15.8 + bob, 5.5, 1.6, 0.8)
        else:
            c.line(SUIT_DARK, (24, 6 + bob), (24, 26 + bob), 0.9)
    else:                                                        # painted facing right
        shift = {0: 0, 1: 3, 2: 0, 3: -3}[frame % 4]
        c.rect(SUIT_DARK, 20 - shift, 44, 6, right_leg, 2)
        c.rect(SUIT_DARK, 22 + shift, 44, 6, left_leg, 2)
        if carrying:
            c.circle(SACK, 13, 31 + bob, 7.5)
            c.circle((170, 126, 60), 11, 28.5 + bob, 2.8)
            c.circle(COLORS["gold"], 15, 26 + bob, 1.6)
        else:
            c.rect(SUIT_DARK, 12, 29 + bob, 7, 13, 3)            # backpack
        c.rect(SUIT, 16, 27 + bob, 17, 20, 6)
        c.rect(SUIT_LIGHT, 24, 28.5 + bob, 6, 12, 3)
        c.rect(SUIT_DARK, 16, 41 + bob, 17, 3)
        c.rect(SUIT_DARK, 21 + shift, 30 + bob, 6, 13, 3)        # the near arm
        c.circle(HOOD, 24, 17 + bob, 11.5)
        c.poly(HOOD, [(17, 9 + bob), (27, 8 + bob), (20, 3.5 + bob)])
        c.circle((40, 58, 96), 18.5, 13 + bob, 4.2)
        c.ellipse(FACE_SHADOW, 23, 11 + bob, 13, 13.5)
        c.rect(VISOR, 26, 15 + bob, 10, 5, 2.5)
        c.rect((225, 250, 255), 29.5, 15.8 + bob, 4.5, 1.6, 0.8)
        if direction == "left":
            c.flipped()
    return c.done()


def thief(facing=(0, 1), frame=0, carrying=False):
    key = ("thief", direction_name(facing), frame % 4, bool(carrying))
    return _remember(key, lambda: _paint_thief(key[1], key[2], key[3]))


# ---------------------------------------------------------------------------
# A guard
# ---------------------------------------------------------------------------
def _paint_guard(direction, frame, chasing):
    c = Canvas(*CHARACTER_SIZE)
    trim = RED if chasing else AMBER
    left_leg, right_leg = _leg_lengths(frame)
    swing = _swing(frame)
    bob = 1 if frame % 2 else 0

    if direction in ("down", "up"):
        c.rect(TROUSERS, 16.5, 44, 6.5, left_leg, 2)
        c.rect(TROUSERS, 25, 44, 6.5, right_leg, 2)
        c.rect(UNIFORM_DARK, 6.5, 28 + bob + swing, 6.5, 15, 3)   # arms
        c.rect(UNIFORM_DARK, 35, 28 + bob - swing, 6.5, 15, 3)
        c.rect(UNIFORM, 11, 26 + bob, 26, 21, 5)                  # body
        if direction == "down":
            c.rect(UNIFORM_DARK, 15, 28 + bob, 18, 15, 3)         # vest
            c.rect(UNIFORM_LIGHT, 12, 27 + bob, 3, 14, 1.5)
            c.rect(trim, 27.5, 30.5 + bob, 4, 5, 1)               # badge
            c.rect((220, 224, 232), 36.5, 40 + bob - swing, 3.5, 7, 1)        # torch
            c.circle((255, 244, 200), 38.2, 47.5 + bob - swing, 2.2)
        else:
            c.rect(UNIFORM_DARK, 14, 31 + bob, 20, 5, 1)
            c.rect(trim, 16, 32.5 + bob, 16, 2, 1)
        c.rect(trim, 11, 26 + bob, 7.5, 3.6, 1.8)                 # shoulder marks
        c.rect(trim, 29.5, 26 + bob, 7.5, 3.6, 1.8)
        c.rect((20, 24, 38), 11, 42 + bob, 26, 3)                 # belt
        c.circle(SKIN, 24, 17.5 + bob, 8.6)                       # head
        if direction == "down":
            c.circle((40, 30, 30), 20.6, 19 + bob, 1.25)
            c.circle((40, 30, 30), 27.4, 19 + bob, 1.25)
            c.ellipse(CAP, 14, 6.5 + bob, 20, 11)
            c.rect((16, 20, 34), 14.5, 13.5 + bob, 19, 3.2, 1.6)  # brim
            c.circle(trim, 24, 10.5 + bob, 2.1)
        else:
            c.ellipse(CAP, 14, 6.5 + bob, 20, 15)
            c.rect((16, 20, 34), 15, 18 + bob, 18, 2.4, 1.2)
    else:                                                         # painted facing right
        shift = {0: 0, 1: 3, 2: 0, 3: -3}[frame % 4]
        c.rect(TROUSERS, 19.5 - shift, 44, 6.5, right_leg, 2)
        c.rect(TROUSERS, 22 + shift, 44, 6.5, left_leg, 2)
        c.rect(UNIFORM, 14.5, 26 + bob, 19, 21, 5)
        c.rect(UNIFORM_DARK, 22, 28 + bob, 10, 15, 3)
        c.rect(trim, 18, 26 + bob, 9, 3.6, 1.8)
        c.rect((20, 24, 38), 14.5, 42 + bob, 19, 3)
        c.rect(UNIFORM_DARK, 21 + shift, 29 + bob, 6.5, 13, 3)    # the near arm
        c.rect((220, 224, 232), 26 + shift, 38 + bob, 8, 3.5, 1)  # torch held forward
        c.circle((255, 244, 200), 34.5 + shift, 39.7 + bob, 2.2)
        c.circle(SKIN, 24.5, 17.5 + bob, 8.6)
        c.circle((40, 30, 30), 29.6, 19 + bob, 1.25)
        c.ellipse(CAP, 14.5, 6.5 + bob, 19, 11.5)
        c.rect((16, 20, 34), 24, 13.5 + bob, 12.5, 3.2, 1.6)      # brim
        c.circle(trim, 30, 10.5 + bob, 1.9)
        if direction == "left":
            c.flipped()
    return c.done()


def guard(facing=(1, 0), frame=0, chasing=False):
    key = ("guard", direction_name(facing), frame % 4, bool(chasing))
    return _remember(key, lambda: _paint_guard(key[1], key[2], key[3]))


# ---------------------------------------------------------------------------
# Three-quarter views for the isometric vault.
#
# In the isometric view a character faces one of four diagonals.  Two pictures
# are painted - facing down-right (we see the front) and facing up-right (we
# see the back) - and mirrored for the two left-hand directions.
#
#     grid (+1, 0) -> down-right      grid (0, +1) -> down-left
#     grid (-1, 0) -> up-left         grid (0, -1) -> up-right
# ---------------------------------------------------------------------------
ISO_SCALE = 1.2                     # characters are drawn a little larger in the isometric vault
ISO_SIZE = (round(CHARACTER_SIZE[0] * ISO_SCALE), round(CHARACTER_SIZE[1] * ISO_SCALE))
ISO_FEET = (round(FEET[0] * ISO_SCALE), round(FEET[1] * ISO_SCALE))


def iso_direction(facing):
    """Grid facing (dx, dy) -> (front view?, mirrored?)."""
    dx, dy = facing
    if abs(dx) >= abs(dy):
        return (True, False) if dx > 0 else (False, True)       # down-right / up-left
    return (True, True) if dy > 0 else (False, False)           # down-left / up-right


def _paint_thief_iso(front, frame, carrying):
    c = Canvas(*CHARACTER_SIZE)
    left_leg, right_leg = _leg_lengths(frame)
    swing = _swing(frame)
    bob = 1 if frame % 2 else 0
    stride = {0: 0, 1: 1.5, 2: 0, 3: -1.5}[frame % 4]
    c.rect(SUIT_DARK, 16.5 - stride, 44, 6, left_leg, 2)        # legs
    c.rect((16, 24, 44), 24.5 + stride, 44, 6, right_leg, 2)
    if front:
        if carrying:
            c.circle(SACK, 11.5, 29 + bob, 7.5)
            c.circle((170, 126, 60), 9.5, 26.5 + bob, 2.8)
            c.circle(COLORS["gold"], 13, 23.5 + bob, 1.6)
        else:
            c.rect(SUIT_DARK, 9.5, 29 + bob, 7, 13, 3)          # the pack shows behind a shoulder
        c.rect(SUIT_DARK, 11, 30 + bob - swing, 5.5, 13, 3)      # far arm
        c.rect(SUIT, 13.5, 27 + bob, 21, 20, 6)
        c.rect(SUIT_LIGHT, 26, 28.5 + bob, 6.5, 13, 3)
        c.rect(SUIT_DARK, 13.5, 41 + bob, 21, 3)
        c.rect(VISOR, 25, 41 + bob, 4, 3, 1)
        c.rect((26, 38, 66), 31, 29 + bob + swing, 6, 14, 3)     # near arm
        c.circle(HOOD, 24, 17 + bob, 11.5)
        c.poly(HOOD, [(18, 8.5 + bob), (28, 8 + bob), (22, 3.5 + bob)])
        c.circle((40, 58, 96), 18.5, 13 + bob, 4.2)
        c.ellipse(FACE_SHADOW, 18.5, 11 + bob, 16.5, 13.5)
        c.rect(VISOR, 20.5, 15 + bob, 14, 5, 2.5)
        c.rect((225, 250, 255), 24.5, 15.8 + bob, 5.5, 1.6, 0.8)
    else:
        c.rect(SUIT_DARK, 32, 30 + bob + swing, 5.5, 13, 3)      # far arm
        c.rect(SUIT, 13.5, 27 + bob, 21, 20, 6)
        c.rect(SUIT_LIGHT, 28, 28.5 + bob, 5, 12, 2.5)
        c.rect(SUIT_DARK, 13.5, 41 + bob, 21, 3)
        if carrying:
            c.circle(SACK, 21, 35 + bob, 9.5)
            c.circle((170, 126, 60), 18, 32 + bob, 3.2)
            c.rect((92, 64, 28), 17, 25 + bob, 8, 3, 1)
            c.circle(COLORS["gold"], 24.5, 30 + bob, 1.7)
        else:
            c.rect(SUIT_DARK, 14, 29 + bob, 15, 14, 4)           # the pack
            c.rect((30, 44, 76), 16, 31 + bob, 11, 3, 1)
            c.rect(VISOR, 20, 37 + bob, 2, 2)
        c.rect((26, 38, 66), 10.5, 29 + bob - swing, 6, 14, 3)   # near arm
        c.circle(HOOD, 24, 17 + bob, 11.5)
        c.poly(HOOD, [(19, 8 + bob), (29, 8.5 + bob), (25, 3.5 + bob)])
        c.circle((40, 58, 96), 20, 12.5 + bob, 4.2)
        c.line(SUIT_DARK, (22, 6 + bob), (21, 26 + bob), 0.9)
        c.rect(VISOR, 32.5, 15 + bob, 3.2, 5, 1.5)               # a sliver of the visor
    return c


def thief_iso(facing=(1, 0), frame=0, carrying=False):
    front, mirrored = iso_direction(facing)
    key = ("thief_iso", front, mirrored, frame % 4, bool(carrying))

    def build():
        canvas = _paint_thief_iso(front, frame % 4, bool(carrying))
        return (canvas.flipped() if mirrored else canvas).done(ISO_SIZE)

    return _remember(key, build)


def _paint_guard_iso(front, frame, chasing):
    c = Canvas(*CHARACTER_SIZE)
    trim = RED if chasing else AMBER
    left_leg, right_leg = _leg_lengths(frame)
    swing = _swing(frame)
    bob = 1 if frame % 2 else 0
    stride = {0: 0, 1: 1.5, 2: 0, 3: -1.5}[frame % 4]
    c.rect(TROUSERS, 16 - stride, 44, 6.5, left_leg, 2)
    c.rect((20, 24, 38), 24.5 + stride, 44, 6.5, right_leg, 2)
    if front:
        c.rect(UNIFORM_DARK, 8, 29 + bob - swing, 6, 14, 3)       # far arm
        c.rect(UNIFORM, 11.5, 26 + bob, 25, 21, 5)
        c.rect(UNIFORM_DARK, 17, 28 + bob, 17, 15, 3)             # vest
        c.rect(UNIFORM_LIGHT, 31, 27.5 + bob, 3.5, 13, 1.5)
        c.rect(trim, 28.5, 30.5 + bob, 4, 5, 1)                   # badge
        c.rect(trim, 11.5, 26 + bob, 7, 3.6, 1.8)
        c.rect(trim, 29.5, 26 + bob, 7, 3.6, 1.8)
        c.rect((20, 24, 38), 11.5, 42 + bob, 25, 3)
        c.rect(UNIFORM_DARK, 33.5, 28 + bob + swing, 6.5, 13, 3)  # near arm, holding the torch
        c.rect((220, 224, 232), 36, 39 + bob + swing, 7, 3.6, 1)
        c.circle((255, 244, 200), 43.5, 40.8 + bob + swing, 2.3)
        c.circle(SKIN, 24.5, 17.5 + bob, 8.6)
        c.circle((40, 30, 30), 23, 19 + bob, 1.25)
        c.circle((40, 30, 30), 29.4, 19 + bob, 1.25)
        c.ellipse(CAP, 14.5, 6.5 + bob, 20, 11)
        c.rect((16, 20, 34), 18, 13.5 + bob, 18, 3.2, 1.6)        # brim
        c.circle(trim, 27, 10.5 + bob, 2.1)
    else:
        c.rect(UNIFORM_DARK, 34, 29 + bob + swing, 6, 14, 3)      # far arm, holding the torch
        c.rect((220, 224, 232), 36, 36 + bob + swing, 6, 3.4, 1)
        c.circle((255, 244, 200), 42.5, 37.5 + bob + swing, 2.1)
        c.rect(UNIFORM, 11.5, 26 + bob, 25, 21, 5)
        c.rect(UNIFORM_DARK, 14, 31 + bob, 19, 5, 1)
        c.rect(trim, 16, 32.5 + bob, 15, 2, 1)
        c.rect(trim, 11.5, 26 + bob, 7, 3.6, 1.8)
        c.rect(trim, 29.5, 26 + bob, 7, 3.6, 1.8)
        c.rect((20, 24, 38), 11.5, 42 + bob, 25, 3)
        c.rect(UNIFORM_DARK, 8, 28 + bob - swing, 6.5, 14, 3)     # near arm
        c.circle(SKIN, 24, 17.5 + bob, 8.6)
        c.ellipse(CAP, 14, 6.5 + bob, 20, 15)
        c.rect((16, 20, 34), 22, 17.5 + bob, 13, 2.4, 1.2)
    return c


def guard_iso(facing=(1, 0), frame=0, chasing=False):
    front, mirrored = iso_direction(facing)
    key = ("guard_iso", front, mirrored, frame % 4, bool(chasing))

    def build():
        canvas = _paint_guard_iso(front, frame % 4, bool(chasing))
        return (canvas.flipped() if mirrored else canvas).done(ISO_SIZE)

    return _remember(key, build)


def ghost(picture, alpha):
    """A see-through copy of a picture, for showing a character behind a wall."""
    key = ("ghost", id(picture), alpha)

    def build():
        copy = picture.copy()
        copy.fill((255, 255, 255, alpha), special_flags=pygame.BLEND_RGBA_MULT)
        return copy

    return _remember(key, build)


# ---------------------------------------------------------------------------
# A camera, seen from above.  'angle' in radians; 0 = looking right.
# ---------------------------------------------------------------------------
CAMERA_ANGLES = 48


def _paint_camera_base():
    c = Canvas(40, 40)
    c.circle((10, 13, 22), 20, 21.5, 11.5)
    c.circle((44, 54, 78), 20, 20, 11)
    c.circle((92, 108, 142), 20, 20, 11, 1.4)
    c.circle((26, 33, 50), 20, 20, 5)
    return c.done()


def _paint_camera_head(alert):
    c = Canvas(40, 40)
    c.rect((12, 16, 26), 9, 14.5, 23, 13, 3.5)                   # shadow under the head
    c.rect((80, 94, 126), 9, 13, 21, 12, 3.5)
    c.rect((116, 132, 168), 10.5, 14, 17, 2.4, 1.2)
    c.rect((30, 38, 56), 27, 14, 8, 10, 2)
    lens = RED if alert else COLORS["accent"]
    c.circle((8, 10, 18), 34, 19, 4.4)
    c.circle(lens, 34, 19, 3)
    c.circle((255, 255, 255), 33, 18, 1)
    return c.surface                                             # kept large for rotating


def camera(angle=0.0, alert=False):
    step = int(round((angle % math.tau) / math.tau * CAMERA_ANGLES)) % CAMERA_ANGLES

    def build():
        base = _remember(("camera_base",), _paint_camera_base).copy()
        head = _remember(("camera_head", bool(alert)), lambda: _paint_camera_head(alert))
        turned = pygame.transform.rotozoom(head, -step * 360.0 / CAMERA_ANGLES, 1.0 / SCALE)
        base.blit(turned, turned.get_rect(center=(20, 20)))
        return base

    return _remember(("camera", step, bool(alert)), build)


# ---------------------------------------------------------------------------
# Items
# ---------------------------------------------------------------------------
def _paint_key():
    c = Canvas(ITEM_SIZE, ITEM_SIZE)
    gold, light, dark = COLORS["gold"], (255, 236, 150), (150, 100, 8)
    c.circle(dark, 12.5, 21, 7.6, 3.6)
    c.rect(dark, 17.5, 19.5, 17, 4, 1)
    c.rect(dark, 27, 22.5, 3.4, 6, 1)
    c.rect(dark, 31.4, 22.5, 3, 4.6, 1)
    c.circle(gold, 12, 20, 7.4, 3.4)
    c.rect(gold, 17, 18.4, 17, 3.6, 1)
    c.rect(gold, 26.6, 21, 3.2, 6, 1)
    c.rect(gold, 31, 21, 2.8, 4.6, 1)
    c.rect(light, 18, 18.8, 14, 1.2, 0.6)
    c.circle(light, 10, 17.5, 1.6)
    return c.done()


def _paint_gold():
    c = Canvas(ITEM_SIZE, ITEM_SIZE)
    top, front, side = (255, 222, 104), (226, 160, 24), (160, 104, 6)

    def bar(x, y):
        c.poly(side, [(x + 14, y + 2), (x + 17, y + 6), (x + 17, y + 12), (x + 14, y + 12)])
        c.poly(front, [(x - 1, y + 6), (x + 17, y + 6), (x + 17, y + 12), (x - 1, y + 12)])
        c.poly(top, [(x + 2, y), (x + 14, y), (x + 17, y + 6), (x - 1, y + 6)])
        c.line((255, 246, 190), (x + 3.5, y + 1.6), (x + 12, y + 1.6), 0.9)

    bar(4, 19)
    bar(20, 19)
    bar(12, 9)
    return c.done()


def _paint_gem():
    c = Canvas(ITEM_SIZE, ITEM_SIZE)
    light, mid, dark = (222, 208, 255), COLORS["purple"], (96, 70, 200)
    c.poly(dark, [(20, 34), (7, 17), (33, 17)])
    c.poly(mid, [(7, 17), (13, 8), (27, 8), (33, 17)])
    c.poly(light, [(13, 8), (20, 8), (16, 17), (7, 17)])
    c.poly((140, 110, 240), [(20, 34), (16, 17), (24, 17)])
    c.poly((190, 170, 255), [(20, 8), (27, 8), (24, 17), (16, 17)])
    c.line((255, 255, 255), (11, 15), (14.5, 10), 1.0)
    return c.done()


def _paint_energy():
    c = Canvas(ITEM_SIZE, ITEM_SIZE)
    green = COLORS["green"]
    c.rect((14, 44, 40), 12, 9, 16, 25, 4)
    c.rect((14, 44, 40), 16.5, 5.5, 7, 5, 1.5)
    c.rect(green, 14, 11, 12, 21, 2.5)
    c.rect((150, 255, 214), 15, 12, 3, 18, 1.5)
    c.poly((8, 40, 34), [(22, 13), (15.5, 22.5), (19.5, 22.5), (17.5, 30), (24.5, 20), (20.5, 20)])
    return c.done()


def _paint_padlock():
    c = Canvas(ITEM_SIZE, ITEM_SIZE)
    c.circle((255, 226, 226), 20, 15, 6.5, 2.6)
    c.rect((255, 226, 226), 11.5, 16, 17, 14, 3)
    c.circle(COLORS["locked"], 20, 22, 2.4)
    c.rect(COLORS["locked"], 19, 22, 2, 5, 1)
    return c.done()


_ITEM_PAINTERS = {"key": _paint_key, "gold": _paint_gold, "gem": _paint_gem,
                  "energy": _paint_energy, "padlock": _paint_padlock}


def item(kind, size=ITEM_SIZE):
    def build():
        picture = _remember(("item", kind, ITEM_SIZE), _ITEM_PAINTERS[kind])
        if size != ITEM_SIZE:
            picture = pygame.transform.smoothscale(picture, (size, size))
        return picture

    if size == ITEM_SIZE:
        return _remember(("item", kind, ITEM_SIZE), _ITEM_PAINTERS[kind])
    return _remember(("item", kind, size), build)


def scaled(picture_key, picture, size):
    """A remembered, resized copy of a picture (for icons in the interface)."""
    return _remember(("scaled", picture_key, size),
                     lambda: pygame.transform.smoothscale(picture, size))


def character_icon(kind, height, **options):
    """A thief or guard picture resized to 'height' pixels tall."""
    picture = thief(**options) if kind == "thief" else guard(**options)
    width = int(height * CHARACTER_SIZE[0] / CHARACTER_SIZE[1])
    return scaled((kind, tuple(sorted(options.items()))), picture, (width, height))


# ---------------------------------------------------------------------------
# The window icon.  "python -m gui.sprites" paints it again into assets/icon.png.
# ---------------------------------------------------------------------------
def make_icon(size=256):
    """Cache's hood and visor on a dark tile, as a square picture."""
    big = size * 2
    picture = pygame.Surface((big, big), pygame.SRCALPHA)
    unit = big / 64.0

    def box(color, x, y, w, h, radius=0, width=0):
        pygame.draw.rect(picture, color, (round(x * unit), round(y * unit), round(w * unit),
                                          round(h * unit)), round(width * unit),
                         border_radius=round(radius * unit))

    def disc(color, x, y, radius):
        pygame.draw.circle(picture, color, (round(x * unit), round(y * unit)), round(radius * unit))

    box((9, 13, 26), 2, 2, 60, 60, 14)
    box(COLORS["gold"], 2, 2, 60, 60, 14, 2)
    disc((70, 110, 170), 31, 31, 21)                      # a rim of light on the hood
    disc(HOOD, 32, 32, 21)
    pygame.draw.polygon(picture, HOOD, [(round(22 * unit), round(15 * unit)),
                                        (round(42 * unit), round(15 * unit)),
                                        (round(32 * unit), round(6 * unit))])
    pygame.draw.ellipse(picture, FACE_SHADOW, (round(17 * unit), round(21 * unit),
                                               round(30 * unit), round(25 * unit)))
    box((10, 60, 82), 16, 27, 32, 12, 6)
    box(VISOR, 17.5, 28.5, 29, 9, 4.5)
    box((225, 250, 255), 21, 30, 11, 2.6, 1.3)
    return pygame.transform.smoothscale(picture, (size, size))


if __name__ == "__main__":
    import os
    pygame.init()
    pygame.display.set_mode((1, 1), pygame.HIDDEN)
    target = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                          "assets", "icon.png")
    pygame.image.save(make_icon(256), target)
    print("saved", target)
