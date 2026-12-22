"""
fx.py - Small visual-effect helpers shared by every screen.

Nothing here knows about the game rules.  It only makes pictures and motion:

    gradients, glows, vignettes     cached pictures (never rebuilt per frame)
    smooth_box                      a rounded box with smooth edges (buttons, cards)
    ease_* / approach               smooth motion that depends on dt
    Particles                       sparks, dust, rain
    Shake                           screen shake
    soften                          a cheap blur
"""

import math
import random

import pygame

from gui import hires

_cache = {}
CACHE_LIMIT = 600


def _remember(key, build):
    image = _cache.get(key)
    if image is None:
        if len(_cache) > CACHE_LIMIT:
            _cache.clear()
        image = build()
        _cache[key] = image
    return image


remember = _remember


@hires.forgets
def clear_cache():
    _cache.clear()


def smooth_box(size, fill, edge=None, radius=12, width=0):
    """
    A rounded box as a picture, with smooth edges.

    pygame.draw.rect draws a rounded corner as a staircase of whole pixels,
    which looks rough on a button and worse once the window is enlarged.  Here
    the box is drawn several times larger and reduced, so every pixel on the
    curve gets the right share of colour.  'edge' and 'width' add an outline
    inside the box.  The picture is remembered: a button is built once.
    """
    size = (max(1, int(size[0])), max(1, int(size[1])))

    def build(k=1.0):               # k: how many times larger than game size (see gui/hires.py)
        final = (max(1, round(size[0] * k)), max(1, round(size[1] * k)))
        times = 4 if final[0] * final[1] <= 160000 else 2       # a card that fills the screen needs less
        unit = times * k                                        # big pixels for one game pixel
        big = pygame.Surface((final[0] * times, final[1] * times), pygame.SRCALPHA)
        outside = edge if (edge is not None and width) else fill
        big.fill((outside[0], outside[1], outside[2], 0))       # clear, but already the colour of the rim
        whole = big.get_rect()
        curve = min(round(radius * unit), min(whole.size) // 2)
        if edge is not None and width:
            pygame.draw.rect(big, edge, whole, border_radius=curve)
            rim = max(1, int(width * k + 0.5)) * times          # a whole number of final pixels
            pygame.draw.rect(big, fill, whole.inflate(-2 * rim, -2 * rim), border_radius=max(0, curve - rim))
        else:
            pygame.draw.rect(big, fill, whole, border_radius=curve)
        return pygame.transform.smoothscale(big, final)

    def make():
        outlined = edge is not None and width
        return hires.mark_solid(hires.picture(build), radius, width if outlined else 0, fill, edge if outlined else fill)
    key = ("smooth_box", size, tuple(fill), tuple(edge) if edge is not None else None, radius, width)
    return _remember(key, make)


# ---------------------------------------------------------------------------
# Motion
# ---------------------------------------------------------------------------
def clamp(value, low=0.0, high=1.0):
    return max(low, min(high, value))


def lerp(a, b, amount):
    return a + (b - a) * amount


def ease_out(t):
    t = clamp(t)
    return 1 - (1 - t) ** 3


def ease_in_out(t):
    t = clamp(t)
    return t * t * (3 - 2 * t)


def ease_out_back(t):
    t = clamp(t)
    c = 1.70158
    return 1 + (c + 1) * (t - 1) ** 3 + c * (t - 1) ** 2


def approach(current, target, sharpness, dt):
    """Move 'current' toward 'target'; the same on every frame rate."""
    return current + (target - current) * (1 - math.exp(-sharpness * dt))


def pulse(time, speed=4.0):
    """A value that swings between 0 and 1."""
    return (math.sin(time * speed) + 1) / 2


# ---------------------------------------------------------------------------
# Cached pictures
# ---------------------------------------------------------------------------
def vertical_gradient(size, top, bottom):
    """A picture fading from 'top' colour to 'bottom' colour (RGB or RGBA)."""
    size = (max(1, int(size[0])), max(1, int(size[1])))
    key = ("vgrad", size, tuple(top), tuple(bottom))

    def build():
        alpha = len(top) == 4 or len(bottom) == 4
        top4 = tuple(top) + ((255,) if len(top) == 3 else ())
        bottom4 = tuple(bottom) + ((255,) if len(bottom) == 3 else ())
        strip = pygame.Surface((1, 64), pygame.SRCALPHA if alpha else 0)
        for row in range(64):
            amount = row / 63
            color = tuple(int(a + (b - a) * amount) for a, b in zip(top4, bottom4))
            strip.set_at((0, row), color if alpha else color[:3])
        return pygame.transform.smoothscale(strip, size)

    return _remember(key, build)


def glow(radius, color, strength=255, power=1.6):
    """A round soft light: 'strength' (0-255) in the centre, fading to nothing."""
    radius = max(2, int(radius))
    key = ("glow", radius, tuple(c // 4 for c in color[:3]), int(strength) // 4, power)

    def build():
        small = max(8, min(64, radius))
        picture = pygame.Surface((small * 2, small * 2), pygame.SRCALPHA)
        steps = small
        for step in range(steps):
            ring = small * (1 - step / steps)
            fade = (step / steps) ** power
            pygame.draw.circle(picture, (color[0], color[1], color[2], int(strength * fade)),
                               (small, small), max(1, int(ring)))
        if small != radius:
            picture = pygame.transform.smoothscale(picture, (radius * 2, radius * 2))
        return picture

    return _remember(key, build)


def light(radius, color, strength=255, power=1.6):
    """
    A round light on black, for ADDING to a picture: the colour itself fades
    to black at the rim (adding ignores transparency, so glow() cannot be used).
    """
    radius = max(2, int(radius))
    key = ("light", radius, tuple(c // 4 for c in color[:3]), int(strength) // 4, power)

    def build():
        small = max(8, min(64, radius))
        picture = pygame.Surface((small * 2, small * 2))
        for step in range(small):
            ring = small * (1 - step / small)
            fade = (step / small) ** power * strength / 255.0
            pygame.draw.circle(picture, tuple(int(c * fade) for c in color[:3]),
                               (small, small), max(1, int(ring)))
        if small != radius:
            picture = pygame.transform.smoothscale(picture, (radius * 2, radius * 2))
        return picture

    return _remember(key, build)


def add_glow(surface, center, radius, color, strength=255):
    """Add light to a picture (brightens what is there)."""
    surface.blit(light(radius, color, strength),
                 (int(center[0] - radius), int(center[1] - radius)),
                 special_flags=pygame.BLEND_RGB_ADD)


def blit_glow(surface, center, radius, color, strength=255):
    """Draw a soft translucent light over a picture."""
    light = glow(radius, color, strength)
    surface.blit(light, (int(center[0] - radius), int(center[1] - radius)))


def vignette(size, strength=170, color=(0, 0, 0)):
    """Dark corners, to pull the eye to the middle of the screen."""
    size = (int(size[0]), int(size[1]))
    key = ("vignette", size, strength, color)

    def build():
        small = pygame.Surface((64, 36), pygame.SRCALPHA)
        for y in range(36):
            for x in range(64):
                dx = (x - 31.5) / 31.5
                dy = (y - 17.5) / 17.5
                distance = min(1.0, (dx * dx + dy * dy) / 1.7)
                small.set_at((x, y), (color[0], color[1], color[2],
                                      int(strength * distance ** 1.7)))
        return pygame.transform.smoothscale(small, size)

    return _remember(key, build)


def blit_vignette(surface, position, size, color, alpha):
    """Draw a coloured edge glow of any strength (one cached picture per colour)."""
    picture = vignette(size, 255, tuple(color))
    picture.set_alpha(max(0, min(255, int(alpha))))
    surface.blit(picture, position)


def edge_glow(surface, rect, color, alpha, depth=44):
    """
    Coloured light creeping in from the four edges of a rectangle.  It is made
    of four thin strips, so it costs far less than a full-size overlay.
    """
    rect = pygame.Rect(rect)
    alpha = max(0, min(255, int(alpha)))
    if alpha <= 2:
        return
    key = ("edge", rect.size, tuple(color[:3]), depth)

    def build():
        solid = tuple(color[:3])
        top = vertical_gradient((rect.width, depth), solid + (230,), solid + (0,)).copy()
        left = pygame.transform.rotate(
            vertical_gradient((rect.height, depth), solid + (230,), solid + (0,)), 90)
        return (top, pygame.transform.flip(top, False, True), left,
                pygame.transform.flip(left, True, False))

    top, bottom, left, right = _remember(key, build)
    for strip, position in ((top, rect.topleft), (bottom, (rect.x, rect.bottom - depth)),
                            (left, rect.topleft), (right, (rect.right - depth, rect.y))):
        strip.set_alpha(alpha)
        surface.blit(strip, position)


def scanlines(size, alpha=26, gap=3):
    """Thin horizontal lines, like a monitor."""
    size = (int(size[0]), int(size[1]))
    key = ("scan", size, alpha, gap)

    def build():
        picture = pygame.Surface(size, pygame.SRCALPHA)
        for y in range(0, size[1], gap):
            pygame.draw.line(picture, (0, 0, 0, alpha), (0, y), (size[0], y))
        return picture

    return _remember(key, build)


def soften(surface, amount=4):
    """A cheap blur: shrink the picture and enlarge it again."""
    width, height = surface.get_size()
    small = pygame.transform.smoothscale(
        surface, (max(1, width // amount), max(1, height // amount)))
    return pygame.transform.smoothscale(small, (width, height))


def tinted(surface, color):
    """A copy of a picture multiplied by a colour (keeps transparency)."""
    copy = surface.copy()
    copy.fill(tuple(color[:3]) + (255,), special_flags=pygame.BLEND_RGBA_MULT)
    return copy


def chamfer_points(rect, cut):
    """Corner points of a rectangle with the top-left and bottom-right corners cut."""
    rect = pygame.Rect(rect)
    cut = min(cut, rect.width // 2, rect.height // 2)
    return [(rect.x + cut, rect.y), (rect.right - 1, rect.y),
            (rect.right - 1, rect.bottom - 1 - cut), (rect.right - 1 - cut, rect.bottom - 1),
            (rect.x, rect.bottom - 1), (rect.x, rect.y + cut)]


def shadow_box(size, radius=10, spread=14, alpha=120):
    """A soft drop shadow for a box of this size."""
    size = (int(size[0]), int(size[1]))
    key = ("shadow", size, radius, spread, alpha)

    def build():
        full = (size[0] + spread * 2, size[1] + spread * 2)
        picture = pygame.Surface(full, pygame.SRCALPHA)
        pygame.draw.rect(picture, (0, 0, 0, alpha),
                         (spread, spread, size[0], size[1]), border_radius=radius)
        return soften(picture, 6)

    return _remember(key, build)


def draw_shadow(surface, rect, radius=10, spread=14, alpha=120, offset=(0, 6)):
    rect = pygame.Rect(rect)
    surface.blit(shadow_box(rect.size, radius, spread, alpha),
                 (rect.x - spread + offset[0], rect.y - spread + offset[1]))


# ---------------------------------------------------------------------------
# Particles
# ---------------------------------------------------------------------------
class Particles:
    """Short-lived glowing dots.  Positions are in the picture's own pixels."""

    LIMIT = 400

    def __init__(self):
        self.items = []     # [x, y, vx, vy, age, life, size, color, gravity, drag]

    def emit(self, position, color, count=10, speed=80, life=0.6, size=3,
             gravity=0.0, spread=math.tau, direction=0.0, drag=2.0):
        for _ in range(count):
            angle = direction + (random.random() - 0.5) * spread
            velocity = speed * (0.35 + 0.65 * random.random())
            self.items.append([position[0], position[1],
                               math.cos(angle) * velocity, math.sin(angle) * velocity,
                               0.0, life * (0.6 + 0.4 * random.random()),
                               size * (0.6 + 0.6 * random.random()), color, gravity, drag])
        if len(self.items) > self.LIMIT:
            self.items = self.items[-self.LIMIT:]

    def update(self, dt):
        alive = []
        for item in self.items:
            item[4] += dt
            if item[4] >= item[5]:
                continue
            slow = math.exp(-item[9] * dt)
            item[2] *= slow
            item[3] = item[3] * slow + item[8] * dt
            item[0] += item[2] * dt
            item[1] += item[3] * dt
            alive.append(item)
        self.items = alive

    def draw(self, surface):
        for x, y, _vx, _vy, age, life, size, color, _g, _d in self.items:
            fade = 1 - age / life
            radius = max(1, int(size * (0.5 + 0.5 * fade)))
            bright = tuple(int(c * fade) for c in color)
            if radius >= 3:
                add_glow(surface, (x, y), radius * 3, color, int(120 * fade))
            surface.fill(bright, (int(x) - radius // 2, int(y) - radius // 2, radius, radius),
                         special_flags=pygame.BLEND_RGB_ADD)

    def clear(self):
        self.items = []


# ---------------------------------------------------------------------------
# Screen shake
# ---------------------------------------------------------------------------
class Shake:
    """Add 'trauma' when something hits; the picture trembles and settles."""

    enabled = True          # switched by the settings screen

    def __init__(self):
        self.trauma = 0.0
        self.time = 0.0

    def add(self, amount):
        self.trauma = min(1.0, self.trauma + amount)

    def update(self, dt):
        self.time += dt
        self.trauma = max(0.0, self.trauma - dt * 1.6)

    def offset(self, strength=9.0):
        if self.trauma <= 0 or not Shake.enabled:
            return (0, 0)
        power = self.trauma * self.trauma * strength
        return (int(math.sin(self.time * 61.0) * power),
                int(math.cos(self.time * 47.0) * power))
