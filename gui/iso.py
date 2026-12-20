"""
iso.py - Turns the flat grid of the game into an isometric world.

The game itself stays a flat grid of tiles: positions, walls, paths and rules
are exactly what environment/ says.  This file is only a way of LOOKING at
that grid, from above and to one side:

    project(x, y, z)     grid position (and height) -> pixel on the map picture
    draw_box(...)        a solid box with a top and the two sides we can see
    wall and prop pictures, themes

          grid +x runs down-right on screen, grid +y runs down-left.
          A tile is a diamond 48 pixels wide and 24 high.

Things further "down" the screen are nearer to the viewer, so everything is
drawn in order of x + y ("depth"): what is near covers what is far.
"""

import pygame

from gui.theme import COLORS, mix_colors

TILE_W, TILE_H = 48, 24
HALF_W, HALF_H = TILE_W // 2, TILE_H // 2
ORIGIN = (416, 84)              # where the top corner of tile (0, 0) is on the map picture

# Heights of walls in pixels.  Walls are cut low on purpose (like a model with
# the roof off), so the rooms behind them stay visible.
HEIGHT_FAR = 42                 # the two outer walls at the back
HEIGHT_WALL = 24                # walls inside the building
HEIGHT_NEAR = 7                 # the two outer walls at the front
HEIGHT_DOOR = 22

_sprites = {}


def project(x, y, z=0.0):
    """Grid position (may be fractional) and height in pixels -> map pixel."""
    return (ORIGIN[0] + (x - y) * HALF_W, ORIGIN[1] + (x + y) * HALF_H - z)


def tile_center(x, y, z=0.0):
    """The middle of tile (x, y) on the map picture."""
    px, py = project(x + 0.5, y + 0.5, z)
    return (int(px), int(py))


def diamond(x, y, z=0.0, inset=0.0):
    """The four corners of tile (x, y): top, right, bottom, left."""
    a, b = inset, 1.0 - inset
    return [project(x + a, y + a, z), project(x + b, y + a, z),
            project(x + b, y + b, z), project(x + a, y + b, z)]


def depth_of(x, y):
    """How near a grid position is to the viewer.  Larger = drawn later."""
    return x + y


# ---------------------------------------------------------------------------
# Themes: each vault gets one, chosen from its seed, so layouts look different.
# Only colours and the kind of furniture change - never the layout itself.
# ---------------------------------------------------------------------------
THEMES = [
    {
        "name": "MERIDIAN STEEL",
        "floor": ((92, 104, 138), (99, 112, 147)), "seam": (62, 73, 104),
        "restricted": ((152, 72, 90), (160, 78, 96)), "restricted_seam": (112, 50, 66),
        "wall_top": (112, 128, 168), "wall_left": (66, 80, 116), "wall_right": (40, 50, 80),
        "trim": COLORS["accent"], "ambient": (97, 109, 158), "lamp": (150, 190, 235),
        "prop": "server",
    },
    {
        "name": "OBSIDIAN",
        "floor": ((84, 86, 108), (92, 94, 118)), "seam": (52, 54, 76),
        "restricted": ((150, 62, 104), (158, 68, 112)), "restricted_seam": (104, 40, 72),
        "wall_top": (78, 80, 106), "wall_left": (46, 46, 70), "wall_right": (26, 26, 46),
        "trim": (230, 96, 220), "ambient": (90, 88, 145), "lamp": (220, 150, 235),
        "prop": "glass",
    },
    {
        "name": "MARBLE BANK",
        "floor": ((142, 132, 122), (152, 142, 130)), "seam": (98, 88, 80),
        "restricted": ((168, 92, 78), (176, 98, 84)), "restricted_seam": (120, 62, 52),
        "wall_top": (176, 164, 146), "wall_left": (118, 106, 92), "wall_right": (78, 68, 60),
        "trim": COLORS["gold"], "ambient": (113, 103, 132), "lamp": (255, 214, 150),
        "prop": "crate",
    },
    {
        "name": "EMERALD ARCHIVE",
        "floor": ((78, 118, 116), (84, 126, 124)), "seam": (50, 82, 82),
        "restricted": ((150, 84, 76), (158, 90, 82)), "restricted_seam": (108, 56, 50),
        "wall_top": (86, 138, 122), "wall_left": (48, 90, 82), "wall_right": (28, 58, 56),
        "trim": (255, 190, 90), "ambient": (88, 119, 145), "lamp": (170, 240, 200),
        "prop": "cabinet",
    },
]


def theme_index(seed):
    """The demo vault is always Meridian Steel; a seeded vault picks by its seed."""
    return 0 if seed is None else seed % len(THEMES)


# ---------------------------------------------------------------------------
# Boxes
# ---------------------------------------------------------------------------
def draw_box(surface, point, x0, y0, x1, y1, z0, z1, top, left, right, edge=None,
             show_left=True, show_right=True):
    """
    A solid box standing on the grid.  'point' is a function (x, y, z) -> pixel.
    Only the faces we can see are drawn: the top, the face on the +y side
    ("left" on screen) and the face on the +x side ("right" on screen).
    """
    if show_left:
        pygame.draw.polygon(surface, left, [point(x0, y1, z1), point(x1, y1, z1),
                                            point(x1, y1, z0), point(x0, y1, z0)])
    if show_right:
        pygame.draw.polygon(surface, right, [point(x1, y0, z1), point(x1, y1, z1),
                                             point(x1, y1, z0), point(x1, y0, z0)])
    corners = [point(x0, y0, z1), point(x1, y0, z1), point(x1, y1, z1), point(x0, y1, z1)]
    pygame.draw.polygon(surface, top, corners)
    if edge is not None:
        pygame.draw.lines(surface, edge, False, [corners[3], corners[2], corners[1]], 1)


def box_at(surface, tile_x, tile_y, x0, y0, x1, y1, z0, z1, top, left, right, edge=None):
    """draw_box straight onto the map picture, inside tile (tile_x, tile_y)."""
    draw_box(surface, lambda x, y, z: project(tile_x + x, tile_y + y, z),
             x0, y0, x1, y1, z0, z1, top, left, right, edge)


class Sprite:
    """A small picture of one tile's worth of scenery, with its anchor."""

    def __init__(self, height):
        self.height = height
        self.surface = pygame.Surface((TILE_W + 2, TILE_H + height + 3), pygame.SRCALPHA)

    def point(self, x, y, z=0.0):
        return (1 + HALF_W + (x - y) * HALF_W, 1 + self.height + (x + y) * HALF_H - z)

    def box(self, x0, y0, x1, y1, z0, z1, top, left, right, edge=None,
            show_left=True, show_right=True):
        draw_box(self.surface, self.point, x0, y0, x1, y1, z0, z1, top, left, right, edge,
                 show_left, show_right)

    def position(self, tile_x, tile_y):
        """Where to draw this picture so it stands on tile (tile_x, tile_y)."""
        px, py = project(tile_x, tile_y)
        return (int(px) - HALF_W - 1, int(py) - self.height - 1)


def _shade(color, amount):
    return tuple(max(0, min(255, int(c + amount))) for c in color)


# ---------------------------------------------------------------------------
# Walls.  'open_sides' says which neighbours are NOT walls: (north, south, west, east)
# north = y-1, south = y+1 (its face is the left one), west = x-1, east = x+1 (right face).
# ---------------------------------------------------------------------------
def wall_sprite(theme, height, open_sides, variant=0, feature=None):
    key = ("wall", theme, height, open_sides, variant, feature)
    if key not in _sprites:
        _sprites[key] = _paint_wall(THEMES[theme], height, open_sides, variant, feature)
    return _sprites[key]


def _paint_wall(colors, height, open_sides, variant, feature):
    north, south, west, east = open_sides
    sprite = Sprite(height)
    top = _shade(colors["wall_top"], (variant % 3 - 1) * 3)
    left, right = colors["wall_left"], colors["wall_right"]
    sprite.box(0, 0, 1, 1, 0, height, top, left, right, None, show_left=south, show_right=east)
    p = sprite.point
    surface = sprite.surface
    light = _shade(top, 46)
    dark = _shade(right, -12)
    # the top: bright edges where the wall ends, a sunk panel in the middle
    if north:
        pygame.draw.line(surface, light, p(0, 0, height), p(1, 0, height))
    if west:
        pygame.draw.line(surface, light, p(0, 0, height), p(0, 1, height))
    if south:
        pygame.draw.line(surface, light, p(0, 1, height), p(1, 1, height))
    if east:
        pygame.draw.line(surface, _shade(top, 20), p(1, 0, height), p(1, 1, height))
    inset = 0.2
    pygame.draw.polygon(surface, _shade(top, -9), [p(inset, inset, height), p(1 - inset, inset, height),
                                                   p(1 - inset, 1 - inset, height),
                                                   p(inset, 1 - inset, height)])
    if height >= 16:
        trim = colors["trim"]
        if south:                                   # the face on the left
            pygame.draw.line(surface, dark, p(0, 1, 0), p(1, 1, 0))
            pygame.draw.line(surface, _shade(left, 22), p(0, 1, height - 4), p(1, 1, height - 4))
            if variant % 2 == 0:
                pygame.draw.line(surface, _shade(left, -14), p(0.5, 1, height - 5), p(0.5, 1, 1))
            if feature == "lamp":
                _face_lamp(surface, p, True, height, colors["lamp"])
            elif feature == "terminal":
                _face_terminal(surface, p, True, height, trim)
            elif feature == "stripe":
                pygame.draw.line(surface, mix_colors(left, trim, 0.7), p(0.08, 1, 5), p(0.92, 1, 5), 2)
        if east:                                    # the face on the right
            pygame.draw.line(surface, dark, p(1, 0, 0), p(1, 1, 0))
            pygame.draw.line(surface, _shade(right, 20), p(1, 0, height - 4), p(1, 1, height - 4))
            if variant % 2 == 1:
                pygame.draw.line(surface, _shade(right, -12), p(1, 0.5, height - 5), p(1, 0.5, 1))
            if feature == "lamp":
                _face_lamp(surface, p, False, height, colors["lamp"])
            elif feature == "terminal":
                _face_terminal(surface, p, False, height, trim)
            elif feature == "stripe":
                pygame.draw.line(surface, mix_colors(right, trim, 0.6), p(1, 0.08, 5), p(1, 0.92, 5), 2)
    return sprite


def _face_point(p, on_left, along, z):
    return p(along, 1, z) if on_left else p(1, along, z)


def _face_lamp(surface, p, on_left, height, color):
    """A small wall light on a face."""
    a = _face_point(p, on_left, 0.38, height - 7)
    b = _face_point(p, on_left, 0.62, height - 7)
    c = _face_point(p, on_left, 0.62, height - 11)
    d = _face_point(p, on_left, 0.38, height - 11)
    pygame.draw.polygon(surface, color, [a, b, c, d])
    pygame.draw.polygon(surface, (255, 255, 255), [a, b, c, d], 1)


def _face_terminal(surface, p, on_left, height, color):
    """A security keypad with a lit screen, beside a vault door."""
    corners = [_face_point(p, on_left, 0.3, height - 4), _face_point(p, on_left, 0.72, height - 4),
               _face_point(p, on_left, 0.72, 4), _face_point(p, on_left, 0.3, 4)]
    pygame.draw.polygon(surface, (10, 14, 24), corners)
    screen = [_face_point(p, on_left, 0.36, height - 6), _face_point(p, on_left, 0.66, height - 6),
              _face_point(p, on_left, 0.66, height - 12), _face_point(p, on_left, 0.36, height - 12)]
    pygame.draw.polygon(surface, color, screen)
    for row in range(2):
        for column in range(3):
            dot = _face_point(p, on_left, 0.4 + column * 0.11, 9 - row * 3)
            surface.set_at((int(dot[0]), int(dot[1])), (200, 214, 240))


# ---------------------------------------------------------------------------
# Furniture.  A group of wall tiles that stands alone in a room (not joined to
# the outer walls) is still a wall to the game - nobody can walk through it -
# but it is SHOWN as something a vault would contain.
# ---------------------------------------------------------------------------
def prop_sprite(theme, open_sides, variant=0, lit=False):
    key = ("prop", theme, open_sides, variant % 4, lit)
    if key not in _sprites:
        _sprites[key] = _PROP_PAINTERS[THEMES[theme]["prop"]](THEMES[theme], open_sides,
                                                              variant % 4, lit)
    return _sprites[key]


def _paint_server(colors, open_sides, variant, lit):
    """A rack of machines with rows of small lights."""
    _north, south, _west, east = open_sides
    height = 26
    sprite = Sprite(height)
    sprite.box(0.04, 0.04, 0.96, 0.96, 0, height, (44, 54, 80), (22, 28, 46), (14, 18, 32),
               (96, 114, 156), south, east)
    p = sprite.point
    for row in range(4):
        z = height - 5 - row * 5
        if south:
            pygame.draw.line(sprite.surface, (36, 46, 72), p(0.1, 0.96, z), p(0.9, 0.96, z))
            for column in range(4):
                on = (row + column + variant + (1 if lit else 0)) % 3 != 0
                color = (COLORS["green"] if (row + column) % 4 else COLORS["accent"]) if on \
                    else (24, 40, 48)
                dot = p(0.18 + column * 0.2, 0.96, z - 2)
                sprite.surface.fill(color, (int(dot[0]), int(dot[1]), 2, 2))
        if east:
            pygame.draw.line(sprite.surface, (26, 34, 56), p(0.96, 0.1, z), p(0.96, 0.9, z))
            for column in range(3):
                on = (row * 2 + column + variant + (1 if lit else 0)) % 3 != 0
                dot = p(0.96, 0.24 + column * 0.24, z - 2)
                sprite.surface.fill(COLORS["orange"] if on else (40, 30, 24),
                                    (int(dot[0]), int(dot[1]), 2, 2))
    return sprite


def _paint_crate(colors, open_sides, variant, lit):
    """Strapped wooden crates, some stacked two high."""
    _north, south, _west, east = open_sides
    tall = variant % 2 == 0
    height = 26 if tall else 15
    sprite = Sprite(height)
    wood, side, dark = (176, 132, 82), (132, 94, 56), (96, 66, 40)
    sprite.box(0.06, 0.06, 0.94, 0.94, 0, 15, wood, side, dark, (214, 172, 116), south, east)
    p = sprite.point
    if south:
        pygame.draw.line(sprite.surface, dark, p(0.06, 0.94, 14), p(0.94, 0.94, 1), 2)
        pygame.draw.line(sprite.surface, dark, p(0.06, 0.94, 1), p(0.94, 0.94, 14), 2)
    if east:
        pygame.draw.line(sprite.surface, (70, 48, 30), p(0.94, 0.06, 14), p(0.94, 0.94, 1), 2)
    if tall:
        sprite.box(0.2, 0.16, 0.8, 0.76, 15, height, (190, 146, 94), (140, 102, 62), (104, 72, 44),
                   (224, 184, 128))
        pygame.draw.line(sprite.surface, (104, 72, 44), p(0.2, 0.76, 25), p(0.8, 0.76, 16), 2)
    return sprite


def _paint_glass(colors, open_sides, variant, lit):
    """A display case: a dark plinth and a glass box with something bright inside."""
    _north, south, _west, east = open_sides
    height = 28
    sprite = Sprite(height)
    sprite.box(0.08, 0.08, 0.92, 0.92, 0, 10, (70, 70, 96), (42, 42, 64), (26, 26, 44),
               (150, 150, 190), south, east)
    p = sprite.point
    glow = COLORS["gold"] if variant % 2 else (150, 230, 255)
    centre = p(0.5, 0.5, 16)
    pygame.draw.circle(sprite.surface, glow + (70,), (int(centre[0]), int(centre[1])), 9)
    pygame.draw.polygon(sprite.surface, glow, [(centre[0], centre[1] - 6), (centre[0] + 5, centre[1]),
                                               (centre[0], centre[1] + 5), (centre[0] - 5, centre[1])])
    case = Sprite(height)                               # the glass, laid over what is inside
    case.box(0.14, 0.14, 0.86, 0.86, 10, height, (170, 220, 255, 50), (150, 200, 240, 44),
             (110, 160, 210, 44), (220, 240, 255))
    sprite.surface.blit(case.surface, (0, 0))
    for x, y in ((0.14, 0.86), (0.86, 0.86), (0.86, 0.14)):
        pygame.draw.line(sprite.surface, (210, 235, 255), p(x, y, 10), p(x, y, height))
    return sprite


def _paint_cabinet(colors, open_sides, variant, lit):
    """Steel filing cabinets with brass handles."""
    _north, south, _west, east = open_sides
    height = 24
    sprite = Sprite(height)
    sprite.box(0.05, 0.05, 0.95, 0.95, 0, height, (96, 150, 134), (52, 96, 88), (32, 62, 60),
               (150, 206, 186), south, east)
    p = sprite.point
    brass = (255, 200, 110)
    for row in range(3):
        z = height - 4 - row * 7
        if south:
            pygame.draw.line(sprite.surface, (36, 70, 66), p(0.05, 0.95, z + 3), p(0.95, 0.95, z + 3))
            pygame.draw.line(sprite.surface, brass, p(0.4, 0.95, z), p(0.6, 0.95, z), 2)
        if east:
            pygame.draw.line(sprite.surface, (22, 46, 46), p(0.95, 0.05, z + 3), p(0.95, 0.95, z + 3))
            pygame.draw.line(sprite.surface, (200, 150, 80), p(0.95, 0.4, z), p(0.95, 0.6, z), 2)
    return sprite


_PROP_PAINTERS = {"server": _paint_server, "crate": _paint_crate, "glass": _paint_glass,
                  "cabinet": _paint_cabinet}


def clear_cache():
    _sprites.clear()
