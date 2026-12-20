"""
theme.py - Window size, colours, fonts and text drawing.

Every screen uses these, so the whole game has one look.
"""

import pygame

WINDOW_WIDTH = 1280
WINDOW_HEIGHT = 720

# Dark theme with a cyan accent
COLORS = {
    "background": (10, 13, 19),
    "panel": (18, 23, 33),
    "panel_light": (27, 34, 48),
    "border": (45, 56, 76),
    "text": (226, 232, 240),
    "muted": (132, 145, 165),
    "accent": (34, 211, 238),       # cyan  - the thief and main highlights
    "gold": (250, 204, 21),         # loot and keys
    "red": (248, 81, 73),           # danger, guards
    "orange": (251, 146, 60),       # warnings
    "green": (52, 211, 153),        # success, exit
    "purple": (167, 139, 250),      # gems
    "floor_a": (17, 22, 32),
    "floor_b": (20, 26, 38),
    "restricted": (44, 21, 30),
    "restricted_line": (70, 31, 44),
    "wall": (36, 44, 61),
    "wall_top": (58, 70, 94),
    "door": (73, 89, 122),
    "locked": (150, 46, 56),
}

_font_cache = {}


def get_font(size, bold=False):
    """Create (and remember) a font. Uses a clean system font if available."""
    key = (size, bold)
    if key not in _font_cache:
        names = "segoeui,calibri,helveticaneue,arial,dejavusans"
        _font_cache[key] = pygame.font.SysFont(names, size, bold=bold)
    return _font_cache[key]


def clear_font_cache():
    """Forget all fonts (needed if Pygame is shut down and started again)."""
    _font_cache.clear()


def mix_colors(color_a, color_b, amount):
    """Blend two colours. amount=0 gives color_a, amount=1 gives color_b."""
    return tuple(int(a + (b - a) * amount) for a, b in zip(color_a, color_b))


def draw_text(surface, text, font, color, position, anchor="topleft", max_width=None):
    """
    Draw text.  'anchor' says which point of the text 'position' refers to.
    With max_width, text that is too long is cut and ends in "..".
    """
    if max_width is not None and font.size(text)[0] > max_width:
        while text and font.size(text + "..")[0] > max_width:
            text = text[:-1]
        text += ".."
    image = font.render(text, True, color)
    rect = image.get_rect()
    setattr(rect, anchor, position)
    surface.blit(image, rect)
    return rect
