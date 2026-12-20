"""
comic.py - The artwork of the story introduction, painted by code.

Each of the seven panels is built from two or three layers (far, middle, near).
The layers are painted once, twice as large as needed and then shrunk, which
gives smooth "inked" edges.  While a panel is on screen its layers drift at
different speeds (parallax) and a small animate function adds the moving
parts: rain, sweeping torches, a blinking visor, the watching eye.

The characters are the same ones the game shows: Cache the thief (hood, cyan
visor), the guards (cap, amber trim, torch) and the red lens of the Security AI.
"""

import math
import random

import pygame

from algorithms import astar
from environment.vault import Vault, ITEM_KEY, ITEM_GOLD, ITEM_GEM
from gui import fx, sprites
from gui.backdrop import make_skyline
from gui.theme import COLORS, get_font

ART_WIDTH, ART_HEIGHT = 1180, 500       # a little wider than the frame, for the drift
INK = (4, 6, 12)
NIGHT = (8, 12, 26)
CYAN = COLORS["accent"]
GOLD = COLORS["gold"]
RED = COLORS["red"]
AMBER = COLORS["orange"]
SUIT = (20, 30, 54)
SUIT_RIM = (70, 110, 170)


class Ink:
    """A drawing board twice the final size.  All numbers are in final pixels."""

    S = 2

    def __init__(self, solid=None):
        size = (ART_WIDTH * self.S, ART_HEIGHT * self.S)
        if solid is None:
            self.surface = pygame.Surface(size, pygame.SRCALPHA)
        else:
            self.surface = pygame.Surface(size)
            self.surface.fill(solid)

    def _p(self, point):
        return (round(point[0] * self.S), round(point[1] * self.S))

    def rect(self, color, x, y, w, h, radius=0, width=0):
        pygame.draw.rect(self.surface, color, (round(x * self.S), round(y * self.S),
                                               round(w * self.S), round(h * self.S)),
                         round(width * self.S), border_radius=round(radius * self.S))

    def gradient(self, x, y, w, h, top, bottom):
        picture = fx.vertical_gradient((round(w * self.S), round(h * self.S)), top, bottom)
        self.surface.blit(picture, (round(x * self.S), round(y * self.S)))

    def circle(self, color, x, y, radius, width=0):
        pygame.draw.circle(self.surface, color, self._p((x, y)), round(radius * self.S),
                           round(width * self.S))

    def ellipse(self, color, x, y, w, h, width=0):
        pygame.draw.ellipse(self.surface, color, (round(x * self.S), round(y * self.S),
                                                  round(w * self.S), round(h * self.S)),
                            round(width * self.S))

    def poly(self, color, points, width=0):
        pygame.draw.polygon(self.surface, color, [self._p(p) for p in points],
                            round(width * self.S))

    def line(self, color, start, end, width=1.0):
        pygame.draw.line(self.surface, color, self._p(start), self._p(end),
                         max(1, round(width * self.S)))

    def lines(self, color, points, width=1.0, closed=False):
        pygame.draw.lines(self.surface, color, closed, [self._p(p) for p in points],
                          max(1, round(width * self.S)))

    def glow(self, x, y, radius, color, strength=160):
        picture = fx.glow(round(radius * self.S), color, strength)
        self.surface.blit(picture, (round((x - radius) * self.S), round((y - radius) * self.S)))

    def text(self, text, font, color, x, y, anchor="topleft"):
        """Lettering.  The font should be twice the wanted size."""
        picture = font.render(text, True, color)
        box = picture.get_rect()
        setattr(box, anchor, self._p((x, y)))
        self.surface.blit(picture, box)

    def paste(self, picture, x, y, scale=1.0):
        """Put a small picture (for example a game sprite) into the artwork."""
        size = (round(picture.get_width() * scale * self.S),
                round(picture.get_height() * scale * self.S))
        self.surface.blit(pygame.transform.smoothscale(picture, size), self._p((x, y)))

    def halftone(self, x, y, w, h, color, spacing=9, largest=3.4, rising=True):
        """Comic-book dots that grow from nothing to 'largest' down (or up) the area."""
        row = 0
        yy = y
        while yy < y + h:
            amount = (yy - y) / h
            radius = largest * (amount if rising else 1 - amount)
            if radius > 0.4:
                xx = x + (spacing / 2 if row % 2 else 0)
                while xx < x + w:
                    self.circle(color, xx, yy, radius)
                    xx += spacing
            yy += spacing * 0.86
            row += 1

    def done(self):
        return pygame.transform.smoothscale(self.surface, (ART_WIDTH, ART_HEIGHT))


# ---------------------------------------------------------------------------
# The cast
# ---------------------------------------------------------------------------
def draw_cache(ink, x, y, s=1.0, pose="stand", flip=False, loot=False):
    """
    Cache, as a dark figure with a glowing visor.  (x, y) is where the feet
    are; 's' scales the figure (1.0 is about 110 pixels tall).
    """
    def p(px, py):
        return (x + (-px if flip else px) * s, y + py * s)

    if pose == "crouch":
        ink.poly(SUIT, [p(-26, 0), p(-30, -26), p(-12, -50), p(16, -46), p(30, -20), p(28, 0)])
        ink.poly(SUIT, [p(8, -20), p(34, -30), p(44, -6), p(40, 0), p(20, 0)])      # front knee
        ink.poly(SUIT, [p(10, -44), p(30, -36), p(40, -14), p(32, -12), p(22, -30)])  # arm
        head = p(8, -62)
    elif pose == "leap":
        ink.poly(SUIT, [p(-52, -18), p(-30, -40), p(-8, -44), p(-14, -30), p(-36, -22), p(-58, -6)])
        ink.poly(SUIT, [p(-14, -36), p(22, -66), p(40, -52), p(4, -24)])              # body
        ink.poly(SUIT, [p(-6, -30), p(6, -4), p(30, 6), p(34, -4), p(16, -12), p(8, -36)])
        ink.poly(SUIT, [p(28, -58), p(62, -66), p(74, -58), p(40, -46)])              # reaching arm
        ink.poly((14, 22, 40), [p(-10, -44), p(-70, -62), p(-52, -40), p(-84, -34), p(-20, -28)])
        ink.poly(SUIT, [p(20, -64), p(34, -84), p(46, -70), p(36, -54)])              # neck
        head = p(38, -76)
    else:                                                                             # standing
        ink.poly(SUIT, [p(-14, 0), p(-16, -44), p(-2, -44), p(-3, 0)])
        ink.poly(SUIT, [p(3, 0), p(2, -44), p(16, -44), p(15, 0)])
        ink.poly(SUIT, [p(-20, -84), p(20, -84), p(17, -40), p(-17, -40)])
        ink.poly(SUIT, [p(-20, -82), p(-28, -46), p(-21, -42), p(-13, -76)])
        ink.poly(SUIT, [p(20, -82), p(28, -46), p(21, -42), p(13, -76)])
        head = p(0, -98)
    if loot:
        bag = p(-24, -58)
        ink.circle((120, 86, 40), bag[0], bag[1], 15 * s)
        ink.circle((170, 126, 60), bag[0] - 4 * s, bag[1] - 5 * s, 5 * s)
        ink.circle(GOLD, bag[0] + 6 * s, bag[1] - 9 * s, 3 * s)
    # the hood, with a rim of moonlight, and the visor
    ink.circle(SUIT_RIM, head[0] - 1.5 * s, head[1] - 1.5 * s, 15 * s)
    ink.circle(SUIT, head[0], head[1], 15 * s)
    peak = (-1 if flip else 1) * 2 * s
    ink.poly(SUIT, [(head[0] - 9 * s, head[1] - 11 * s), (head[0] + 9 * s, head[1] - 11 * s),
                    (head[0] - peak, head[1] - 21 * s)])
    face = 4 * s * (-1 if flip else 1)
    ink.ellipse((6, 9, 18), head[0] - 10 * s + face, head[1] - 7 * s, 20 * s, 16 * s)
    ink.glow(head[0] + face, head[1] + 0.5 * s, 20 * s, CYAN, 130)
    ink.rect(CYAN, head[0] - 9 * s + face, head[1] - 3 * s, 18 * s, 6.5 * s, 3 * s)
    ink.rect((230, 250, 255), head[0] - 6 * s + face, head[1] - 2 * s, 6 * s, 2 * s, 1 * s)
    return head


def draw_guard(ink, x, y, s=1.0, flip=False, alarmed=False):
    """A guard as a dark figure: cap, shoulder marks and a torch."""
    trim = RED if alarmed else AMBER
    body = (16, 22, 38)

    def p(px, py):
        return (x + (-px if flip else px) * s, y + py * s)

    ink.poly(body, [p(-16, 0), p(-18, -46), p(-3, -46), p(-3, 0)])
    ink.poly(body, [p(3, 0), p(3, -46), p(18, -46), p(16, 0)])
    ink.poly(body, [p(-24, -88), p(24, -88), p(20, -42), p(-20, -42)])
    ink.poly(body, [p(-24, -86), p(-32, -48), p(-24, -44), p(-16, -80)])
    ink.poly(body, [p(22, -84), p(46, -62), p(42, -54), p(16, -72)])                  # torch arm
    ink.rect(trim, p(-24, -88)[0] if not flip else p(-10, -88)[0], y - 88 * s, 14 * s, 5 * s, 2 * s)
    ink.rect(trim, p(10, -88)[0] if not flip else p(24, -88)[0], y - 88 * s, 14 * s, 5 * s, 2 * s)
    head = p(0, -102)
    ink.circle((206, 164, 128), head[0], head[1], 12 * s)
    ink.ellipse(body, head[0] - 15 * s, head[1] - 17 * s, 30 * s, 16 * s)
    brim = p(4, -106)
    ink.rect((8, 11, 20), min(brim[0], brim[0] + (-1 if flip else 1) * 16 * s), brim[1],
             16 * s, 4 * s, 2 * s)
    ink.circle(trim, head[0], head[1] - 11 * s, 3 * s)
    torch = p(46, -58)
    ink.circle((255, 240, 190), torch[0], torch[1], 4 * s)
    return torch


def draw_lens(ink, x, y, radius, rings=True):
    """The eye of the Security AI."""
    ink.glow(x, y, radius * 2.4, RED, 150)
    ink.circle((12, 6, 10), x, y, radius)
    ink.circle(RED, x, y, radius, max(1.5, radius * 0.07))
    if rings:
        ink.circle((120, 26, 30), x, y, radius * 0.78, max(1, radius * 0.04))
        for index in range(12):                                   # the iris
            angle = index * math.tau / 12
            ink.line((150, 34, 36), (x + math.cos(angle) * radius * 0.34, y + math.sin(angle) * radius * 0.34),
                     (x + math.cos(angle) * radius * 0.74, y + math.sin(angle) * radius * 0.74),
                     max(1, radius * 0.035))
    ink.circle((200, 40, 44), x, y, radius * 0.4)
    ink.circle((255, 120, 110), x, y, radius * 0.24)
    ink.circle((255, 240, 236), x - radius * 0.08, y - radius * 0.08, radius * 0.08)


def _sky(ink, top=(5, 8, 22), middle=(12, 24, 54), low=(30, 56, 96), horizon=330):
    ink.gradient(0, 0, ART_WIDTH, horizon, top, middle)
    ink.gradient(0, horizon, ART_WIDTH, ART_HEIGHT - horizon, middle, low)


def _moon(ink, x, y, radius):
    ink.glow(x, y, radius * 3.6, (50, 90, 150), 150)
    ink.glow(x, y, radius * 1.8, (120, 160, 220), 150)
    ink.circle((228, 238, 252), x, y, radius)
    for dx, dy, r in ((-0.32, -0.2, 0.2), (0.26, 0.16, 0.27), (-0.1, 0.42, 0.13), (0.4, -0.36, 0.11)):
        ink.circle((204, 218, 238), x + dx * radius, y + dy * radius, r * radius)


def _stars(ink, count, seed, below=300):
    rng = random.Random(seed)
    for _ in range(count):
        bright = rng.randint(90, 220)
        ink.circle((bright, bright, min(255, bright + 30)), rng.uniform(0, ART_WIDTH),
                   rng.uniform(0, below), rng.choice((0.6, 0.8, 1.2)))


# ---------------------------------------------------------------------------
# Panel 1 - the city and the Meridian Reserve
# ---------------------------------------------------------------------------
def panel_city():
    far = Ink(NIGHT)
    _sky(far)
    _stars(far, 120, 3)
    _moon(far, 250, 120, 62)
    far.halftone(0, 250, ART_WIDTH, 130, (40, 70, 116), 10, 3.2)
    skyline, _ = make_skyline(ART_WIDTH, ART_HEIGHT, 400, 5, (12, 20, 42), lit=0.12,
                              min_w=36, max_w=90, min_h=80, max_h=230, window=(2, 3),
                              gap=(4, 6), dim=0.6)
    far.paste(skyline, 0, 0)

    mid = Ink()
    stone, shade, rim = (16, 24, 46), (10, 15, 30), (58, 84, 132)
    cx = 700                                                     # the Reserve stands here
    mid.rect(shade, cx - 150, 120, 300, 300)                     # tower block
    mid.rect(stone, cx - 150, 120, 12, 300)
    mid.rect(rim, cx - 150, 120, 300, 3)
    for row in range(7):                                         # tower windows
        for column in range(9):
            lit = (row * 7 + column * 3) % 11 == 0
            mid.rect((255, 206, 120) if lit else (22, 32, 58), cx - 128 + column * 30, 142 + row * 26,
                     14, 15)
    mid.rect(stone, cx - 250, 300, 500, 130)                     # the hall
    mid.poly((22, 32, 60), [(cx - 270, 300), (cx + 270, 300), (cx, 232)])
    mid.lines(rim, [(cx - 270, 300), (cx, 232), (cx + 270, 300)], 2.5)
    mid.rect((24, 36, 66), cx - 250, 300, 500, 14)
    for index in range(7):                                       # columns, lit from below
        x = cx - 228 + index * 70
        mid.gradient(x, 316, 34, 114, (30, 44, 78), (86, 96, 120))
        mid.rect(rim, x, 316, 4, 114)
        mid.rect((30, 44, 78), x - 5, 312, 44, 8)
    mid.rect((10, 15, 30), cx - 30, 356, 60, 74)                 # the great door
    mid.rect(GOLD, cx - 30, 356, 60, 3)
    for step in range(4):                                        # the steps
        mid.rect((20 + step * 5, 30 + step * 6, 56 + step * 8), cx - 270 - step * 14, 430 + step * 16,
                 540 + step * 28, 16)
    mid.rect((6, 9, 18), cx - 128, 206, 256, 30, 3)              # the sign
    mid.rect(GOLD, cx - 128, 206, 256, 30, 3, 1.5)
    mid.text("MERIDIAN RESERVE", get_font(40, True), GOLD, cx, 221, "center")

    near = Ink()
    roof = (4, 6, 14)
    near.poly(roof, [(0, 500), (0, 392), (300, 374), (330, 500)])
    near.rect(roof, 0, 380, 304, 10)
    near.rect(roof, 60, 300, 8, 84)                              # antenna
    near.line(roof, (40, 320), (88, 320), 3)
    near.rect(roof, 190, 338, 46, 44, 3)                         # a vent box
    near.poly(roof, [(960, 500), (990, 430), (1180, 412), (1180, 500)])
    draw_cache(near, 150, 380, 0.62, "crouch")
    return [(far.done(), 0.25), (mid.done(), 0.6), (near.done(), 1.0)]


def animate_city(surface, rect, t, view):
    beam = pygame.Surface(rect.size, pygame.SRCALPHA)            # searchlights behind the hall
    for origin, speed, phase in ((470, 0.5, 0.0), (930, 0.37, 2.0)):
        angle = -1.57 + math.sin(t * speed + phase) * 0.5
        foot = view.local(origin, 420, 0.6)
        tip = (foot[0] + math.cos(angle) * 620, foot[1] + math.sin(angle) * 620)
        side = (math.cos(angle + 1.57) * 26, math.sin(angle + 1.57) * 26)
        pygame.draw.polygon(beam, (170, 210, 255, 24), [foot, (tip[0] - side[0], tip[1] - side[1]),
                                                         (tip[0] + side[0], tip[1] + side[1])])
    surface.blit(beam, rect.topleft)
    _rain(surface, rect, t, 90)


def _rain(surface, rect, t, count):
    rng = random.Random(int(t * 24))
    for _ in range(count):
        x = rect.x + rng.randint(0, rect.width)
        y = rect.y + rng.randint(0, rect.height - 20)
        length = rng.randint(10, 24)
        pygame.draw.line(surface, (110, 140, 190), (x, y), (x - length // 4, y + length))


# ---------------------------------------------------------------------------
# Panel 2 - the prize
# ---------------------------------------------------------------------------
def panel_vault():
    far = Ink((10, 14, 26))
    far.gradient(0, 0, ART_WIDTH, 360, (16, 22, 40), (30, 40, 66))
    far.gradient(0, 360, ART_WIDTH, 140, (22, 30, 52), (8, 11, 22))
    for x in range(0, ART_WIDTH, 118):                           # wall plates
        far.line((12, 17, 32), (x, 0), (x, 360), 2)
        for y in (30, 330):
            far.circle((52, 66, 100), x + 14, y, 3)
    cx, cy = 720, 214                                            # the round door
    far.glow(cx, cy, 330, (255, 190, 80), 120)
    far.circle((40, 52, 84), cx, cy, 190)
    far.circle((96, 112, 150), cx, cy, 190, 10)
    far.circle((66, 80, 116), cx, cy, 160)
    far.circle((30, 40, 66), cx, cy, 160, 4)
    for index in range(16):                                      # bolts
        angle = index * math.tau / 16
        far.circle((140, 156, 190), cx + math.cos(angle) * 174, cy + math.sin(angle) * 174, 7)
        far.circle((40, 52, 84), cx + math.cos(angle) * 174, cy + math.sin(angle) * 174, 3)
    far.circle((44, 56, 90), cx, cy, 108)
    far.circle((120, 136, 174), cx, cy, 108, 5)
    for index in range(5):                                       # the wheel
        angle = index * math.tau / 5 + 0.3
        far.line((150, 166, 200), (cx, cy), (cx + math.cos(angle) * 96, cy + math.sin(angle) * 96), 9)
        far.circle((176, 190, 220), cx + math.cos(angle) * 96, cy + math.sin(angle) * 96, 12)
    far.circle((176, 190, 220), cx, cy, 26)
    far.circle(GOLD, cx, cy, 12)
    far.rect((255, 224, 130), cx - 196, cy - 120, 5, 240, 2)     # light from the gap
    far.halftone(0, 360, ART_WIDTH, 140, (40, 54, 86), 11, 3.0)

    mid = Ink()
    for index, (x, height) in enumerate(((330, 70), (450, 96), (980, 82), (1080, 60))):
        mid.gradient(x - 44, 432 - height, 88, height + 68, (52, 64, 98), (18, 24, 42))
        mid.rect((120, 136, 176), x - 50, 426 - height, 100, 10, 2)
        top = 426 - height
        if index % 2 == 0:
            for row, bars in enumerate((3, 2, 1)):               # a pile of gold
                for bar in range(bars):
                    bx = x - bars * 17 + bar * 34
                    by = top - 18 - row * 17
                    mid.poly((226, 160, 24), [(bx, by + 17), (bx + 30, by + 17), (bx + 30, by + 6), (bx, by + 6)])
                    mid.poly((255, 222, 104), [(bx + 4, by), (bx + 26, by), (bx + 30, by + 6), (bx, by + 6)])
            mid.glow(x, top - 30, 70, (255, 200, 80), 90)
        else:
            for dx, color in ((-20, COLORS["purple"]), (12, (120, 220, 255))):   # gems
                mid.poly(color, [(x + dx, top - 8), (x + dx + 14, top - 26), (x + dx + 28, top - 8),
                                 (x + dx + 14, top - 2)])
                mid.poly((240, 236, 255), [(x + dx + 6, top - 16), (x + dx + 14, top - 26),
                                           (x + dx + 14, top - 14)])
            mid.glow(x, top - 16, 60, COLORS["purple"], 90)

    near = Ink()
    near.gradient(60, 330, 180, 170, (40, 50, 80), (10, 14, 26))  # the key, under glass
    near.rect((150, 166, 200), 50, 322, 200, 12, 3)
    near.glow(150, 262, 120, (255, 200, 80), 110)
    near.ellipse((180, 220, 255), 84, 196, 132, 134, 2.5)
    near.rect((180, 220, 255), 84, 262, 132, 62, 0, 2.5)
    near.paste(sprites.item("key"), 100, 222, 2.5)
    near.line((255, 255, 255), (104, 226), (120, 208), 3)
    return [(far.done(), 0.3), (mid.done(), 0.65), (near.done(), 1.0)]


def animate_vault(surface, rect, t, view):
    lasers = pygame.Surface(rect.size, pygame.SRCALPHA)
    for index, (x1, x2) in enumerate(((300, 1120), (1140, 280), (360, 1060))):
        y1 = 340 + index * 36 + math.sin(t * 0.8 + index) * 6
        y2 = 420 - index * 30 + math.cos(t * 0.6 + index) * 6
        alpha = 110 + int(60 * math.sin(t * 5 + index * 2))
        a, b = view.local(x1, y1, 0.65), view.local(x2, y2, 0.65)
        pygame.draw.line(lasers, (255, 70, 70, alpha // 4), a, b, 8)
        pygame.draw.line(lasers, (255, 70, 70, alpha), a, b, 2)
    surface.blit(lasers, rect.topleft)
    for index, (x, y) in enumerate(((330, 320), (350, 300), (985, 310), (455, 312), (1082, 352))):
        twinkle = math.sin(t * 3 + index * 1.9)
        if twinkle > 0.4:
            size = int(4 + 9 * (twinkle - 0.4))
            px, py = view.screen(x, y, 0.65)
            pygame.draw.line(surface, (255, 255, 255), (px - size, py), (px + size, py), 2)
            pygame.draw.line(surface, (255, 255, 255), (px, py - size), (px, py + size), 2)


# ---------------------------------------------------------------------------
# Panel 3 - the thief
# ---------------------------------------------------------------------------
def panel_thief():
    far = Ink(NIGHT)
    _sky(far, (4, 7, 20), (14, 28, 62), (36, 66, 110), 360)
    _stars(far, 90, 9, 240)
    _moon(far, 560, 210, 170)
    far.halftone(0, 300, ART_WIDTH, 200, (26, 48, 86), 12, 4.0)
    rng = random.Random(4)
    for _ in range(46):                                          # city lights, out of focus
        color = rng.choice(((255, 196, 110), (150, 215, 255), (255, 120, 100)))
        far.glow(rng.uniform(0, ART_WIDTH), rng.uniform(400, 500), rng.uniform(8, 22), color, 80)

    mid = Ink()
    cx = 470                                                     # Cache, close up
    dark, rim = (14, 22, 42), (120, 170, 230)
    mid.poly(rim, [(cx - 252, 500), (cx - 196, 358), (cx - 74, 308), (cx + 96, 306), (cx + 212, 366),
                   (cx + 262, 500)])
    mid.poly(dark, [(cx - 244, 500), (cx - 188, 364), (cx - 70, 314), (cx + 92, 312), (cx + 204, 372),
                    (cx + 252, 500)])
    mid.ellipse(rim, cx - 140, 54, 286, 310)
    mid.ellipse(dark, cx - 134, 60, 276, 304)                    # the hood
    mid.poly(dark, [(cx - 70, 80), (cx + 80, 78), (cx + 8, 22)])
    mid.lines(rim, [(cx - 66, 78), (cx + 8, 24), (cx + 78, 76)], 3)
    mid.ellipse((5, 8, 16), cx - 96, 112, 216, 214)              # the face, in shadow
    mid.glow(cx + 12, 212, 170, CYAN, 120)
    mid.rect((10, 60, 82), cx - 90, 182, 204, 66, 30)            # the visor
    mid.rect(CYAN, cx - 84, 188, 192, 54, 26)
    mid.rect((190, 244, 255), cx - 66, 196, 84, 12, 6)
    for index in range(7):                                       # a map reflected in the visor
        mid.line((16, 110, 140), (cx - 60 + index * 26, 214), (cx - 60 + index * 26, 236), 1.5)
    mid.line((16, 110, 140), (cx - 70, 224), (cx + 98, 224), 1.5)
    mid.poly((10, 16, 32), [(cx - 150, 350), (cx - 60, 322), (cx + 70, 322), (cx + 150, 356),
                            (cx + 60, 380), (cx - 60, 378)])    # the collar

    near = Ink()
    near.poly((6, 9, 18), [(820, 500), (860, 430), (930, 410), (960, 500)])   # the hand
    near.rect((16, 24, 44), 846, 404, 96, 22, 8)
    near.glow(900, 330, 190, CYAN, 70)
    grid = [(760 + column * 56 + row * 14, 380 - row * 34) for row in range(5) for column in range(6)]
    for row in range(5):                                         # the plan: a graph
        near.line((30, 130, 170), grid[row * 6], grid[row * 6 + 5], 1.5)
    for column in range(6):
        near.line((30, 130, 170), grid[column], grid[24 + column], 1.5)
    for point in grid:
        near.circle((40, 170, 210), point[0], point[1], 3)
    return [(far.done(), 0.2), (mid.done(), 0.6), (near.done(), 1.0)]


THIEF_ROUTE = [0, 1, 7, 8, 14, 15, 21, 22, 28, 29]              # a path through the graph


def animate_thief(surface, rect, t, view):
    grid = [(760 + column * 56 + row * 14, 380 - row * 34) for row in range(5) for column in range(6)]
    reach = (t * 3.0) % (len(THIEF_ROUTE) + 4)                   # the path lights up node by node
    points = [view.screen(grid[i][0], grid[i][1], 1.0) for i in THIEF_ROUTE]
    for index in range(len(points) - 1):
        if index + 1 <= reach:
            pygame.draw.line(surface, (220, 250, 255), points[index], points[index + 1], 4)
    for index, point in enumerate(points):
        if index <= reach:
            fx.blit_glow(surface, point, 16, CYAN, 180)
            pygame.draw.circle(surface, (235, 252, 255), point, 5)
    sweep = (t * 0.6) % 1.6                                      # light sliding over the visor
    if sweep < 1.0:
        x, y = view.screen(386 + sweep * 170, 188, 0.6)
        shine = pygame.Surface((26, 54), pygame.SRCALPHA)
        pygame.draw.polygon(shine, (255, 255, 255, 110), [(10, 0), (26, 0), (16, 54), (0, 54)])
        surface.blit(shine, (x, y))


# ---------------------------------------------------------------------------
# Panel 4 - the guards and the cameras
# ---------------------------------------------------------------------------
def panel_guards():
    far = Ink((8, 11, 22))
    vx, vy = 640, 210                                            # vanishing point
    far.poly((20, 28, 50), [(0, 0), (ART_WIDTH, 0), (vx + 110, vy - 70), (vx - 110, vy - 70)])   # ceiling
    far.poly((28, 38, 64), [(0, 0), (vx - 110, vy - 70), (vx - 110, vy + 80), (0, 500)])         # left wall
    far.poly((24, 33, 58), [(ART_WIDTH, 0), (vx + 110, vy - 70), (vx + 110, vy + 80), (ART_WIDTH, 500)])
    far.poly((36, 48, 78), [(0, 500), (vx - 110, vy + 80), (vx + 110, vy + 80), (ART_WIDTH, 500)])  # floor
    far.rect((12, 17, 32), vx - 110, vy - 70, 220, 150)          # the far end
    far.rect((90, 60, 66), vx - 30, vy - 20, 60, 100)            # a locked door, far away
    far.circle(RED, vx, vy + 26, 5)
    for index in range(1, 6):                                    # lines running to the far end
        amount = index / 6.0
        far.line((16, 22, 42), (ART_WIDTH * amount, 500), (vx - 110 + 220 * amount, vy + 80), 2)
    for depth in (0.25, 0.5, 0.75):
        left = (vx - 110) * depth
        right = ART_WIDTH - (ART_WIDTH - vx - 110) * depth
        top = (vy - 70) * depth
        bottom = 500 - (500 - vy - 80) * depth
        far.lines((16, 22, 42), [(left, top), (right, top), (right, bottom), (left, bottom)], 2, True)
    far.halftone(0, 380, ART_WIDTH, 120, (22, 30, 54), 11, 3.4)

    mid = Ink()
    mid.rect((40, 50, 80), 250, 6, 60, 22, 4)                    # a camera on the ceiling
    mid.poly((60, 74, 110), [(262, 28), (300, 28), (318, 62), (280, 70)])
    mid.circle(CYAN, 300, 62, 7)
    mid.ellipse((60, 180, 230, 70), 250, 392, 330, 84)           # its pool of light
    draw_guard(mid, 640, 330, 0.62)                              # one guard far away
    draw_guard(mid, 930, 470, 1.7, flip=True)                    # one guard close, looking our way

    near = Ink()
    near.poly((3, 5, 11), [(0, 0), (170, 0), (214, 500), (0, 500)])   # the pillar Cache hides behind
    near.line((40, 60, 100), (170, 0), (214, 500), 3)
    draw_cache(near, 128, 492, 1.9, "stand", flip=False)
    near.poly((3, 5, 11), [(0, 0), (92, 0), (112, 500), (0, 500)])
    return [(far.done(), 0.25), (mid.done(), 0.6), (near.done(), 1.0)]


def animate_guards(surface, rect, t, view):
    light = pygame.Surface(rect.size, pygame.SRCALPHA)
    sway = math.sin(t * 0.9) * 0.16
    origin = view.local(852, 371, 0.6)                           # the near guard's torch
    for spread, alpha in ((0.34, 30), (0.22, 40), (0.1, 46)):
        angle = math.pi - 0.12 + sway
        a = (origin[0] + math.cos(angle - spread) * 760, origin[1] + math.sin(angle - spread) * 760)
        b = (origin[0] + math.cos(angle + spread) * 760, origin[1] + math.sin(angle + spread) * 760)
        pygame.draw.polygon(light, (255, 226, 160, alpha), [origin, a, b])
    origin = view.local(669, 294, 0.6)                           # the far guard's torch
    angle = 0.5 + math.sin(t * 0.7 + 1) * 0.3
    a = (origin[0] + math.cos(angle - 0.25) * 240, origin[1] + math.sin(angle - 0.25) * 240)
    b = (origin[0] + math.cos(angle + 0.25) * 240, origin[1] + math.sin(angle + 0.25) * 240)
    pygame.draw.polygon(light, (255, 226, 160, 40), [origin, a, b])
    lens = view.local(300, 62, 0.6)                              # the camera's cone
    swing = math.sin(t * 0.8) * 40
    pygame.draw.polygon(light, (90, 200, 255, 38), [lens, (lens[0] - 120 + swing, lens[1] + 378),
                                                    (lens[0] + 210 + swing, lens[1] + 378)])
    surface.blit(light, rect.topleft)
    if int(t * 2) % 2 == 0:
        pygame.draw.circle(surface, RED, view.screen(268, 16, 0.6), 3)


# ---------------------------------------------------------------------------
# Panel 5 - the Security AI
# ---------------------------------------------------------------------------
def panel_sentinel():
    far = Ink((5, 6, 12))
    far.gradient(0, 0, ART_WIDTH, ART_HEIGHT, (10, 8, 16), (4, 5, 10))
    rng = random.Random(12)
    for row in range(4):                                         # a wall of monitors
        for column in range(8):
            x, y = 24 + column * 144, 18 + row * 104
            far.rect((16, 20, 34), x, y, 130, 92, 5)
            far.rect((8, 26, 40), x + 6, y + 6, 118, 80, 3)
            for _ in range(5):                                   # each shows part of the vault
                far.rect((20, 60, 84), x + rng.randint(10, 90), y + rng.randint(10, 60),
                         rng.randint(10, 36), rng.randint(5, 14))
            if rng.random() < 0.3:
                far.circle(CYAN, x + rng.randint(20, 100), y + rng.randint(20, 70), 3)
            far.rect((40, 52, 80), x, y, 130, 92, 5, 1.5)
    veil = pygame.Surface(far.surface.get_size(), pygame.SRCALPHA)
    veil.fill((30, 4, 8, 120))
    far.surface.blit(veil, (0, 0))

    mid = Ink()
    cx, cy = 590, 232
    mid.circle((8, 6, 12), cx, cy, 196)
    mid.circle((60, 16, 22), cx, cy, 196, 6)
    for index in range(24):                                      # the housing
        angle = index * math.tau / 24
        mid.line((90, 24, 30), (cx + math.cos(angle) * 170, cy + math.sin(angle) * 170),
                 (cx + math.cos(angle) * 190, cy + math.sin(angle) * 190), 4)
    draw_lens(mid, cx, cy, 150)
    for side in (-1, 1):                                         # cables
        for index in range(4):
            start = (cx + side * 190, cy - 60 + index * 40)
            end = (cx + side * 640, cy - 150 + index * 110)
            mid.line((30, 12, 18), start, end, 7)

    near = Ink()
    near.poly((3, 4, 9), [(0, 500), (0, 440), (120, 420), (1060, 420), (1180, 440), (1180, 500)])
    near.line((90, 24, 30), (120, 420), (1060, 420), 2)
    rng = random.Random(8)
    for index in range(46):                                      # the console's lights
        color = rng.choice((RED, AMBER, (80, 20, 24), (80, 20, 24)))
        near.rect(color, 140 + index * 20, 440 + (index % 3) * 14, 9, 5, 1)
    return [(far.done(), 0.2), (mid.done(), 0.55), (near.done(), 1.0)]


def animate_sentinel(surface, rect, t, view):
    cx, cy = view.screen(590, 232, 0.55)
    look = (math.sin(t * 0.7) * 26, math.sin(t * 1.1) * 12)       # the pupil follows something
    beat = 0.5 + 0.5 * math.sin(t * 2.4)
    fx.blit_glow(surface, (cx + look[0], cy + look[1]), 90, (255, 60, 50), int(120 + 80 * beat))
    pygame.draw.circle(surface, (255, 200, 190), (int(cx + look[0]), int(cy + look[1])), 20)
    pygame.draw.circle(surface, (40, 4, 8), (int(cx + look[0]), int(cy + look[1])), 9)
    ring = pygame.Surface((420, 420), pygame.SRCALPHA)           # a turning ring of marks
    for index in range(8):
        angle = t * 0.5 + index * math.tau / 8
        pygame.draw.arc(ring, (255, 90, 80, 200), (20, 20, 380, 380), angle, angle + 0.3, 5)
    surface.blit(ring, (cx - 210, cy - 210))
    line_y = rect.y + int((t * 70) % rect.height)                # a scan line down the monitors
    scan = pygame.Surface((rect.width, 3), pygame.SRCALPHA)
    scan.fill((255, 80, 70, 40))
    surface.blit(scan, (rect.x, line_y))


# ---------------------------------------------------------------------------
# Panel 6 - the plan (the real demo vault, with a real A* route)
# ---------------------------------------------------------------------------
PLAN_TILE = 32
PLAN_ORIGIN = (150, -6)
_plan_points = []               # the route in artwork pixels, for the animation


def _plan_route(vault):
    """start -> key -> locked door -> loot -> exit, each leg planned by A*."""
    items = vault.items
    key = next((tile for tile, kind in items.items() if kind == ITEM_KEY), None)
    doors = vault.locked_door_positions()
    loot = [tile for tile, kind in items.items() if kind in (ITEM_GOLD, ITEM_GEM)]
    if key is None or not doors or not loot:
        return [], []
    door = min(doors, key=lambda d: abs(d[0] - key[0]) + abs(d[1] - key[1]))
    prize = min(loot, key=lambda l: abs(l[0] - door[0]) + abs(l[1] - door[1]))
    stops = [vault.start, key, door, prize, vault.exit_pos]
    route = []
    for a, b in zip(stops, stops[1:]):
        leg = astar.find_path(vault, a, b, through_locked_doors=True)
        path = getattr(leg, "path", leg) or []
        route.extend(path if not route else path[1:])
    return route, stops[1:]


def panel_plan():
    far = Ink((10, 34, 74))
    far.gradient(0, 0, ART_WIDTH, ART_HEIGHT, (12, 44, 92), (8, 26, 60))
    for x in range(0, ART_WIDTH, 32):
        far.line((20, 60, 116), (x, 0), (x, ART_HEIGHT), 1 if x % 160 else 2)
    for y in range(0, ART_HEIGHT, 32):
        far.line((20, 60, 116), (0, y), (ART_WIDTH, y), 1 if y % 160 else 2)

    mid = Ink()
    vault = Vault()
    ox, oy = PLAN_ORIGIN
    line = (170, 220, 255)
    for y in range(vault.height):                                # the real walls, as a drawing
        for x in range(vault.width):
            if not vault.is_wall(x, y):
                if vault.is_restricted(x, y):
                    mid.rect((120, 60, 90, 70), ox + x * PLAN_TILE, oy + y * PLAN_TILE, PLAN_TILE, PLAN_TILE)
                continue
            px, py = ox + x * PLAN_TILE, oy + y * PLAN_TILE
            mid.rect((60, 120, 190, 120), px, py, PLAN_TILE, PLAN_TILE)
            if not vault.is_wall(x, y - 1):
                mid.line(line, (px, py), (px + PLAN_TILE, py), 2)
            if not vault.is_wall(x, y + 1):
                mid.line(line, (px, py + PLAN_TILE), (px + PLAN_TILE, py + PLAN_TILE), 2)
            if not vault.is_wall(x - 1, y):
                mid.line(line, (px, py), (px, py + PLAN_TILE), 2)
            if not vault.is_wall(x + 1, y):
                mid.line(line, (px + PLAN_TILE, py), (px + PLAN_TILE, py + PLAN_TILE), 2)
    try:
        route, stops = _plan_route(vault)
    except Exception:
        route, stops = [], []
    _plan_points[:] = [(ox + x * PLAN_TILE + PLAN_TILE / 2, oy + y * PLAN_TILE + PLAN_TILE / 2)
                       for x, y in route]
    names = ("KEY", "DOOR", "LOOT", "EXIT")
    colors = (GOLD, RED, GOLD, COLORS["green"])
    for index, tile in enumerate(stops):                         # numbered stops
        px = ox + tile[0] * PLAN_TILE + PLAN_TILE / 2
        py = oy + tile[1] * PLAN_TILE + PLAN_TILE / 2
        mid.glow(px, py, 34, colors[index], 150)
        mid.circle(colors[index], px, py, 15)
        mid.circle(INK, px, py, 15, 2.5)
        mid.text(str(index + 1), get_font(36, True), INK, px, py + 1, "center")
        mid.text(names[index], get_font(26, True), colors[index], px, py - 30, "center")
    start = (ox + vault.start[0] * PLAN_TILE + PLAN_TILE / 2,
             oy + vault.start[1] * PLAN_TILE + PLAN_TILE / 2)
    mid.circle(CYAN, start[0], start[1], 11)
    mid.circle(INK, start[0], start[1], 11, 2.5)
    mid.text("START", get_font(26, True), CYAN, start[0], start[1] + 26, "center")

    near = Ink()
    near.poly((244, 226, 150), [(18, 30), (128, 22), (134, 132), (24, 140)])        # a note
    near.poly((200, 180, 100), [(24, 140), (134, 132), (128, 138), (30, 146)])
    near.text("A* SEARCH", get_font(30, True, "bubble"), INK, 76, 54, "center")
    near.text("shortest", get_font(28, True, "bubble"), (40, 60, 120), 76, 82, "center")
    near.text("path!", get_font(28, True, "bubble"), (40, 60, 120), 76, 106, "center")
    return [(far.done(), 0.15), (mid.done(), 0.5), (near.done(), 1.0)]


def animate_plan(surface, rect, t, view):
    if len(_plan_points) < 2:
        return
    reach = min(len(_plan_points) - 1, (t * 14.0) % (len(_plan_points) + 30))
    points = [view.screen(x, y, 0.5) for x, y in _plan_points]
    whole = int(reach)
    for index in range(whole):                                   # the route draws itself
        if index % 2 == 0 or index == whole - 1:
            pygame.draw.line(surface, (255, 255, 255), points[index], points[index + 1], 4)
    head = points[whole]
    fx.blit_glow(surface, head, 22, CYAN, 220)
    pygame.draw.circle(surface, (235, 252, 255), (int(head[0]), int(head[1])), 7)


# ---------------------------------------------------------------------------
# Panel 7 - the alarm, and the title
# ---------------------------------------------------------------------------
def panel_run():
    far = Ink((30, 6, 10))
    far.gradient(0, 0, ART_WIDTH, ART_HEIGHT, (120, 22, 28), (26, 6, 12))
    centre = (430, 250)
    rng = random.Random(21)
    for index in range(70):                                      # speed lines
        angle = index * math.tau / 70 + rng.uniform(-0.03, 0.03)
        inner = rng.uniform(150, 260)
        wide = rng.uniform(0.008, 0.03)
        far.poly((10, 4, 8), [
            (centre[0] + math.cos(angle) * inner, centre[1] + math.sin(angle) * inner),
            (centre[0] + math.cos(angle - wide) * 1400, centre[1] + math.sin(angle - wide) * 1400),
            (centre[0] + math.cos(angle + wide) * 1400, centre[1] + math.sin(angle + wide) * 1400)])
    far.glow(centre[0], centre[1], 330, (255, 170, 120), 150)
    far.halftone(0, 0, ART_WIDTH, 200, (60, 10, 16), 11, 3.6, rising=False)

    mid = Ink()
    for x, y, s in ((880, 470, 1.25), (1030, 486, 1.6)):         # the guards give chase
        draw_guard(mid, x, y, s, flip=True, alarmed=True)
    for x, y in ((880, 300), (1040, 286)):                       # they have seen the thief
        mid.rect(RED, x - 13, y - 30, 26, 36, 8)
        mid.text("!", get_font(56, True), (255, 255, 255), x, y - 12, "center")
    mid.rect((40, 8, 12), 1090, 20, 60, 30, 4)                   # an alarm lamp
    mid.circle(RED, 1120, 62, 22)
    mid.circle((255, 200, 190), 1112, 54, 7)

    near = Ink()
    near.poly((6, 4, 8), [(0, 500), (0, 446), (1180, 470), (1180, 500)])
    head = draw_cache(near, 420, 380, 2.5, "leap", loot=True)
    for index in range(5):                                       # coins flying from the sack
        near.circle(GOLD, 330 - index * 38, 232 + index * 20 + (index % 2) * 16, 7 - index)
        near.circle((255, 240, 170), 328 - index * 38, 230 + index * 20 + (index % 2) * 16, 2.5)
    del head
    return [(far.done(), 0.2), (mid.done(), 0.6), (near.done(), 1.0)]


def animate_run(surface, rect, t, view):
    beat = 0.5 + 0.5 * math.sin(t * 7)
    fx.blit_glow(surface, view.screen(1120, 62, 0.6), 150, (255, 60, 50), int(60 + 150 * beat))
    flash = pygame.Surface(rect.size, pygame.SRCALPHA)
    flash.fill((255, 40, 40, int(26 * beat)))
    surface.blit(flash, rect.topleft)


# ---------------------------------------------------------------------------
# The story itself
# ---------------------------------------------------------------------------
# Each text block: (kind, text, (x, y), width).  Positions are inside the frame.
#   "caption"  a narrator's box        "speech"  a speech bubble (white)
#   "machine"  the Security AI speaks  "title"   big lettering
PANELS = [
    {
        "name": "MIDNIGHT",
        "build": panel_city, "animate": animate_city, "light_behind_front": True,
        "text": [
            ("caption", "MIDNIGHT. THE MERIDIAN RESERVE.", (30, 26), 380),
            ("caption", "THE MOST SECURE VAULT IN THE CITY... OR SO ITS OWNERS BELIEVE.", (700, 388), 390),
        ],
    },
    {
        "name": "THE PRIZE",
        "build": panel_vault, "animate": animate_vault,
        "text": [
            ("caption", "BEHIND ONE LOCKED DOOR: GOLD BARS, CUT GEMS, A FORTUNE.", (270, 24), 420),
            ("caption", "ONE KEY OPENS IT. THE KEY NEVER LEAVES THE BUILDING.", (30, 400), 330),
        ],
    },
    {
        "name": "THE THIEF",
        "build": panel_thief, "animate": animate_thief,
        "text": [
            ("caption", "THEY CALL THE THIEF \"CACHE\". NOBODY HAS EVER CAUGHT CACHE.", (30, 26), 330),
            ("speech", "EVERY VAULT IS A MAZE. EVERY MAZE IS A GRAPH. AND EVERY GRAPH HAS A WAY THROUGH.",
             (690, 40), 360, (600, 200)),
        ],
    },
    {
        "name": "THE WATCHERS",
        "build": panel_guards, "animate": animate_guards, "light_behind_front": True,
        "text": [
            ("caption", "GUARDS WALK THEIR ROUTES. CAMERAS SWEEP THEIR ARCS.", (360, 24), 400),
            ("caption", "STEP INTO THE LIGHT, AND THEY SEE YOU. LET A GUARD REACH YOU, AND IT IS OVER.",
             (250, 392), 450),
        ],
    },
    {
        "name": "THE MIND",
        "build": panel_sentinel, "animate": animate_sentinel, "light_behind_front": True,
        "text": [
            ("caption", "AND BEHIND EVERY LENS: A SECURITY MIND THAT LEARNS FROM EVERY BREAK-IN.",
             (30, 26), 380),
            ("machine", "INTRUDER DETECTED.  RAISE ALERT.  LOCK DOOR.  SEND GUARD.", (760, 330), 320,
             (700, 280)),
        ],
    },
    {
        "name": "THE PLAN",
        "build": panel_plan, "animate": animate_plan,
        "text": [
            ("caption", "THE PLAN: FIND THE KEY. OPEN THE VAULT. TAKE THE LOOT. REACH THE EXIT.",
             (680, 26), 410),
            ("caption", "EVERY STEP BURNS ENERGY. LOOT IS HEAVY: CARRYING IT BURNS MORE.", (400, 404), 420),
        ],
    },
    {
        "name": "THE HEIST",
        "build": panel_run, "animate": animate_run,
        "text": [
            ("caption", "CALM. SUSPICIOUS. ALARM. THE MORE THEY SEE, THE HARDER THEY HUNT.", (30, 26), 400),
            ("title", "CACHE ME IF YOU CAN!", (560, 386), 0),
            ("caption", "OUTRUN THE GUARDS. OUTTHINK THE MACHINE.", (700, 60), 300),
        ],
    },
]

PAD_X = (ART_WIDTH - 1120) // 2     # how far the artwork sticks out on each side
PAD_Y = (ART_HEIGHT - 480) // 2


class View:
    """Turns a position in the artwork into a position on screen, for one frame."""

    def __init__(self, rect, drift):
        self.rect = rect
        self.drift = drift          # -PAD_X .. +PAD_X, the same for all layers

    def local(self, x, y, depth):
        """Position inside the frame (for pictures the size of the frame)."""
        return (x - PAD_X + self.drift * depth, y - PAD_Y)

    def screen(self, x, y, depth):
        """Position on the surface the frame is drawn on."""
        return (int(self.rect.x + x - PAD_X + self.drift * depth), int(self.rect.y + y - PAD_Y))


def draw_panel_art(surface, rect, index, t):
    """Paint panel 'index' into 'rect' (1120 x 480) at time t seconds."""
    drift = math.sin(t * 0.22) * PAD_X * 0.9
    view = View(rect, drift)
    old_clip = surface.get_clip()
    surface.set_clip(rect.clip(old_clip) if old_clip else rect)
    layers = layers_of(index)
    behind = PANELS[index].get("light_behind_front", False)
    for number, (picture, depth) in enumerate(layers):
        if behind and number == len(layers) - 1:
            _animate(surface, rect, index, t, view)     # light falls behind the nearest layer
        surface.blit(picture, (rect.x - PAD_X + drift * depth, rect.y - PAD_Y))
    if not behind:
        _animate(surface, rect, index, t, view)
    surface.set_clip(old_clip)


def _animate(surface, rect, index, t, view):
    try:
        PANELS[index]["animate"](surface, rect, t, view)
    except Exception:                               # moving extras are optional
        pass


_built = {}


def layers_of(index):
    """The painted layers of a panel (painted the first time they are needed)."""
    if index not in _built:
        try:
            _built[index] = PANELS[index]["build"]()
        except Exception:                           # a drawing bug must never stop the game
            plain = Ink((14, 20, 36))
            _built[index] = [(plain.done(), 0.0)]
    return _built[index]


def clear():
    _built.clear()
