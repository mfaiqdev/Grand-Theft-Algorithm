"""
theme.py - Window size, colours, fonts and text drawing.

Every screen uses these, so the whole game has one look: "Midnight Heist".

    midnight blue / charcoal   the world
    cyan                       the thief and the interface highlights
    gold                       keys, loot, the vault
    amber                      suspicion
    red                        detection and alarm

Fonts are loaded from assets/fonts (open-licensed, see the OFL files there).
If a font file is missing the game still runs with a system font.
"""

import os

import pygame

WINDOW_WIDTH = 1280
WINDOW_HEIGHT = 720

ASSET_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")

COLORS = {
    # the world
    "background": (7, 10, 18),
    "panel": (13, 18, 30),
    "panel_light": (24, 32, 50),
    "border": (40, 54, 80),
    "border_light": (70, 90, 126),
    # text
    "text": (226, 234, 245),
    "muted": (126, 142, 168),
    "dim": (82, 96, 122),
    # the cast
    "accent": (56, 214, 255),       # cyan  - the thief and main highlights
    "accent_dark": (10, 60, 82),
    "gold": (255, 200, 64),         # loot, keys, the vault
    "gold_dark": (120, 82, 10),
    "red": (255, 76, 76),           # detection, alarm, guards chasing
    "red_dark": (92, 18, 26),
    "orange": (255, 158, 54),       # suspicion, warnings
    "green": (64, 226, 160),        # success, exit, energy
    "purple": (168, 140, 255),      # gems, search overlays
    "ink": (4, 6, 12),
    # the vault
    "floor_a": (38, 46, 66),
    "floor_b": (42, 51, 73),
    "restricted": (62, 34, 48),
    "restricted_line": (112, 44, 60),
    "wall": (64, 78, 108),
    "wall_top": (96, 114, 150),
    "door": (88, 108, 148),
    "locked": (176, 52, 62),
}

FONT_FILES = {
    # family -> (regular file, bold file)
    "ui": ("ChakraPetch-Medium.ttf", "ChakraPetch-Bold.ttf"),
    "light": ("ChakraPetch-Regular.ttf", "ChakraPetch-SemiBold.ttf"),
    "display": ("BebasNeue-Regular.ttf", "BebasNeue-Regular.ttf"),
    "comic": ("Bangers-Regular.ttf", "Bangers-Regular.ttf"),
    "bubble": ("ComicNeue-Bold.ttf", "ComicNeue-Bold.ttf"),
}
FALLBACK_FONTS = "segoeui,calibri,helveticaneue,arial,dejavusans"

_font_cache = {}
_text_cache = {}
TEXT_CACHE_LIMIT = 2500


def get_font(size, bold=False, family="ui"):
    """Create (and remember) a font.  'family' is one of FONT_FILES."""
    key = (size, bold, family)
    if key not in _font_cache:
        _font_cache[key] = _load_font(size, bold, family)
    return _font_cache[key]


def _load_font(size, bold, family):
    names = FONT_FILES.get(family, FONT_FILES["ui"])
    path = os.path.join(ASSET_DIR, "fonts", names[1] if bold else names[0])
    try:
        return pygame.font.Font(path, size)
    except (pygame.error, FileNotFoundError, OSError):
        return pygame.font.SysFont(FALLBACK_FONTS, size, bold=bold)


def clear_font_cache():
    """Forget all fonts (needed if Pygame is shut down and started again)."""
    _font_cache.clear()
    _text_cache.clear()


def mix_colors(color_a, color_b, amount):
    """Blend two colours. amount=0 gives color_a, amount=1 gives color_b."""
    amount = max(0.0, min(1.0, amount))
    return tuple(int(a + (b - a) * amount) for a, b in zip(color_a, color_b))


def render_text(text, font, color):
    """Text as a picture.  Pictures are remembered, so repeated text is cheap."""
    key = (id(font), text, tuple(color))
    image = _text_cache.get(key)
    if image is None:
        if len(_text_cache) > TEXT_CACHE_LIMIT:
            _text_cache.clear()
        image = font.render(text, True, color)
        _text_cache[key] = image
    return image


def fit_text(text, font, max_width):
    """Cut text that is too long so it ends in '..' and fits max_width."""
    if max_width is None or font.size(text)[0] <= max_width:
        return text
    while text and font.size(text + "..")[0] > max_width:
        text = text[:-1]
    return text + ".."


def draw_text(surface, text, font, color, position, anchor="topleft", max_width=None,
              shadow=None, alpha=None):
    """
    Draw text.  'anchor' says which point of the text 'position' refers to.
    With max_width, text that is too long is cut and ends in "..".
    'shadow' is an optional colour drawn one pixel below (helps over pictures).
    """
    text = fit_text(str(text), font, max_width)
    image = render_text(text, font, color)
    rect = image.get_rect()
    setattr(rect, anchor, (int(position[0]), int(position[1])))
    if shadow is not None:
        surface.blit(render_text(text, font, shadow), (rect.x, rect.y + 2))
    if alpha is not None and alpha < 255:
        image = image.copy()
        image.set_alpha(max(0, int(alpha)))
    surface.blit(image, rect)
    return rect


def wrap_text(text, font, max_width):
    """Split text into lines that fit max_width (breaking at spaces)."""
    lines = []
    for paragraph in str(text).split("\n"):
        line = ""
        for word in paragraph.split(" "):
            trial = word if not line else line + " " + word
            if font.size(trial)[0] <= max_width or not line:
                line = trial
            else:
                lines.append(line)
                line = word
        lines.append(line)
    return lines
