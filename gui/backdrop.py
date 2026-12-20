"""
backdrop.py - The city at midnight: the picture behind the menus.

Everything is drawn by code (no image files).  The layers are painted once and
then only moved a little each frame (parallax), so the animated backdrop is
cheap.  Other screens use a darker, still version of the same city, which is
what makes every screen feel like part of one place.
"""

import math
import random

import pygame

from gui import fx
from gui.theme import WINDOW_WIDTH, WINDOW_HEIGHT

MARGIN = 60                         # extra width so layers can slide sideways
SKY_TOP = (4, 7, 18)
SKY_MID = (10, 20, 46)
SKY_LOW = (26, 46, 80)
SEE_THROUGH = (255, 0, 255)
WARM_WINDOW = (255, 196, 110)
COOL_WINDOW = (150, 215, 255)

_layers = {}


def make_skyline(width, height, base_y, seed, color, lit=0.14, min_w=40, max_w=110,
                 min_h=80, max_h=260, window=(3, 4), gap=(5, 7), dim=1.0, antennas=True):
    """
    A row of building silhouettes on a transparent picture.  Returns the
    picture and a list of blinking roof lights [(x, y)].
    """
    rng = random.Random(seed)
    picture = pygame.Surface((width, height), pygame.SRCALPHA)
    beacons = []
    x = -rng.randint(0, 30)
    while x < width:
        w = rng.randint(min_w, max_w)
        h = rng.randint(min_h, max_h)
        top = base_y - h
        body = pygame.Rect(x, top, w, height - top)
        pygame.draw.rect(picture, color, body)
        shade = tuple(min(255, c + 7) for c in color)
        pygame.draw.rect(picture, shade, (x, top, max(2, w // 7), height - top))   # lit edge
        style = rng.random()
        if style < 0.25 and w > 50:                     # a stepped crown
            pygame.draw.rect(picture, color, (x + w // 5, top - 14, w * 3 // 5, 14))
            pygame.draw.rect(picture, color, (x + w * 2 // 5, top - 26, w // 5, 12))
            top_point = (x + w // 2, top - 26)
        elif style < 0.4:                               # a slanted roof
            pygame.draw.polygon(picture, color, [(x, top), (x + w, top), (x + w, top - 18)])
            top_point = (x + w - 2, top - 18)
        else:
            top_point = (x + w // 2, top)
        if antennas and rng.random() < 0.3:
            mast = rng.randint(18, 46)
            pygame.draw.line(picture, color, top_point, (top_point[0], top_point[1] - mast), 2)
            beacons.append((top_point[0], top_point[1] - mast))
        # windows
        step_x, step_y = window[0] + gap[0], window[1] + gap[1]
        for wy in range(top + 10, height - 6, step_y):
            for wx in range(x + 7, x + w - window[0] - 4, step_x):
                roll = rng.random()
                if roll < lit:
                    base = WARM_WINDOW if rng.random() < 0.7 else COOL_WINDOW
                    glow = dim * (0.45 + 0.55 * rng.random())
                    pygame.draw.rect(picture, tuple(int(c * glow) for c in base),
                                     (wx, wy, window[0], window[1]))
                elif roll < lit + 0.35:
                    pygame.draw.rect(picture, tuple(min(255, c + 9) for c in color),
                                     (wx, wy, window[0], window[1]))
        x += w + rng.randint(-6, 14)
    return picture, beacons


def _fast(picture):
    """
    The same picture with one see-through colour instead of per-pixel
    transparency.  The city layers are either solid or empty, so nothing is
    lost, and they draw several times faster.
    """
    solid = pygame.Surface(picture.get_size())
    solid.fill(SEE_THROUGH)
    solid.blit(picture, (0, 0))
    solid.set_colorkey(SEE_THROUGH, pygame.RLEACCEL)
    return solid


def _beam_picture():
    """One searchlight beam pointing straight up, as light on black (for adding)."""
    width, height = 110, 800
    small = pygame.Surface((22, 80))
    for y in range(80):
        reach = 1.5 + 9.5 * (1 - y / 79)               # wide at the top, narrow at the lamp
        for x in range(22):
            edge = max(0.0, 1 - abs(x - 10.5) / reach)
            value = int(34 * edge * (0.35 + 0.65 * y / 79))
            small.set_at((x, y), (value * 4 // 5, value, min(255, value * 5 // 4)))
    return pygame.transform.smoothscale(small, (width, height))


def _build():
    width, height = WINDOW_WIDTH + MARGIN * 2, WINDOW_HEIGHT
    rng = random.Random(28)

    sky = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT))
    sky.blit(fx.vertical_gradient((WINDOW_WIDTH, 420), SKY_TOP, SKY_MID), (0, 0))
    sky.blit(fx.vertical_gradient((WINDOW_WIDTH, 300), SKY_MID, SKY_LOW), (0, 420))
    stars = []
    for _ in range(170):
        x, y = rng.randint(0, WINDOW_WIDTH), rng.randint(0, 430)
        bright = rng.randint(70, 200)
        sky.set_at((x, y), (bright, bright, min(255, bright + 30)))
        if rng.random() < 0.12:
            stars.append((x, y, rng.random() * 6))
    # the moon, with a wide halo
    moon = (1010, 138)
    fx.add_glow(sky, moon, 300, (40, 70, 120), 150)
    fx.add_glow(sky, moon, 120, (90, 130, 190), 150)
    pygame.draw.circle(sky, (226, 236, 250), moon, 54)
    for dx, dy, r in ((-18, -12, 11), (14, 8, 15), (-6, 22, 7), (22, -20, 6)):
        pygame.draw.circle(sky, (203, 216, 236), (moon[0] + dx, moon[1] + dy), r)
    pygame.draw.circle(sky, (238, 245, 255), moon, 54, 2)

    far, far_beacons = make_skyline(width, height, 560, 7, (13, 22, 44), lit=0.10,
                                    min_w=34, max_w=84, min_h=90, max_h=250,
                                    window=(2, 3), gap=(4, 6), dim=0.55)
    mid, mid_beacons = make_skyline(width, height, 610, 11, (8, 14, 30), lit=0.15,
                                    min_w=60, max_w=140, min_h=110, max_h=330,
                                    window=(3, 5), gap=(6, 8), dim=0.8)
    near, _ = make_skyline(width, height, 700, 23, (4, 7, 15), lit=0.05,
                           min_w=150, max_w=300, min_h=40, max_h=130,
                           window=(4, 6), gap=(9, 11), dim=0.5, antennas=False)
    # a water tower and a railing on the near rooftops
    tower_x = 1060
    pygame.draw.rect(near, (4, 7, 15), (tower_x, 520, 58, 52), border_radius=6)
    pygame.draw.polygon(near, (4, 7, 15), [(tower_x - 4, 522), (tower_x + 62, 522),
                                           (tower_x + 29, 498)])
    for leg in (4, 50):
        pygame.draw.line(near, (4, 7, 15), (tower_x + leg, 570), (tower_x + leg - 6, 640), 4)

    fog = pygame.Surface((width, 220), pygame.SRCALPHA)
    for index in range(14):
        band = pygame.Rect(rng.randint(-200, width), rng.randint(0, 180),
                           rng.randint(300, 700), rng.randint(20, 46))
        pygame.draw.ellipse(fog, (70, 110, 160, rng.randint(10, 22)), band)
    fog = fx.soften(fog, 8)

    sky.blit(fx.vignette((WINDOW_WIDTH, WINDOW_HEIGHT), 150), (0, 0))      # dark corners, baked in
    far, mid, near = _fast(far), _fast(mid), _fast(near)
    _layers.update(sky=sky, far=far, mid=mid, near=near, fog=fog, stars=stars, beam=_beam_picture(),
                   beacons=[(x, y, 0.35) for x, y in far_beacons]
                   + [(x, y, 0.6) for x, y in mid_beacons])


def _beam(surface, foot, lean):
    """Add a searchlight standing on 'foot', leaning 'lean' radians from upright."""
    turned = pygame.transform.rotate(_layers["beam"], -math.degrees(lean))
    half = _layers["beam"].get_height() / 2
    centre = (foot[0] + math.sin(lean) * half, foot[1] - math.cos(lean) * half)
    surface.blit(turned, turned.get_rect(center=centre), special_flags=pygame.BLEND_RGB_ADD)


def draw_city(surface, time, pointer=None, rain=True):
    """The animated city.  'pointer' (the mouse) shifts the layers a little."""
    if not _layers:
        _build()
    drift = math.sin(time * 0.07) * 18
    if pointer is not None:
        drift += (pointer[0] / WINDOW_WIDTH - 0.5) * -20
    surface.blit(_layers["sky"], (0, 0))
    for x, y, phase in _layers["stars"]:                 # a few stars twinkle
        if math.sin(time * 1.7 + phase) > 0.6:
            surface.fill((235, 240, 255), (x - 1, y, 3, 1))
            surface.fill((235, 240, 255), (x, y - 1, 1, 3))

    _beam(surface, (300 + drift * 0.3, 600), math.sin(time * 0.31) * 0.42 + 0.2)
    _beam(surface, (820 + drift * 0.3, 600), math.sin(time * 0.23 + 2) * 0.5 - 0.18)

    surface.blit(_layers["far"], (-MARGIN + drift * 0.3, 0))
    surface.blit(_layers["fog"], (-MARGIN + math.sin(time * 0.05) * 50, 400))
    surface.blit(_layers["mid"], (-MARGIN + drift * 0.6, 0))
    blink = math.sin(time * 2.6) > 0.2
    for x, y, depth in _layers["beacons"]:
        if blink:
            px = x - MARGIN + drift * depth
            fx.add_glow(surface, (px, y), 10, (255, 60, 50), 200)
            surface.fill((255, 120, 100), (int(px) - 1, int(y) - 1, 2, 2))
    surface.blit(_layers["near"], (-MARGIN + drift, 0))

    if rain:
        rng = random.Random(int(time * 30))
        for _ in range(70):
            x, y = rng.randint(-40, WINDOW_WIDTH), rng.randint(-20, WINDOW_HEIGHT)
            length = rng.randint(10, 22)
            shade = rng.randint(34, 62)
            pygame.draw.line(surface, (shade, shade + 14, shade + 34), (x, y),
                             (x - length // 4, y + length))


def still_city():
    """A dark, soft, unmoving version of the city for the quieter screens."""
    if "still" not in _layers:
        if not _layers:
            _build()
        picture = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT))
        draw_city(picture, 0.0, rain=False)
        picture = fx.soften(picture, 3)
        veil = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT), pygame.SRCALPHA)
        veil.fill((5, 8, 16, 168))
        picture.blit(veil, (0, 0))
        for x in range(0, WINDOW_WIDTH, 40):              # a faint blueprint grid
            pygame.draw.line(picture, (16, 24, 40), (x, 0), (x, WINDOW_HEIGHT))
        for y in range(0, WINDOW_HEIGHT, 40):
            pygame.draw.line(picture, (16, 24, 40), (0, y), (WINDOW_WIDTH, y))
        _layers["still"] = picture
    return _layers["still"]


def clear():
    """Forget the painted layers (pygame was restarted)."""
    _layers.clear()
