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

from gui import hires

WINDOW_WIDTH = 1280
WINDOW_HEIGHT = 720

ASSET_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")

# One palette for the whole game: the campaign screens (gui/product/kit.py) and
# the AI & DSA Lab screens (gui/screens/) both draw with these colours, so no
# screen looks like it came from a different game.  Plum night, cream paper,
# yellow for "this one", mint for the thief, peach floors and teal walls.
COLORS = {
    # the world
    "background": (38, 24, 46),
    "panel": (58, 36, 62),
    "panel_light": (84, 56, 90),
    "border": (112, 80, 118),
    "border_light": (170, 132, 170),
    "paper": (255, 240, 205),       # buttons and cards
    # text
    "text": (255, 240, 205),
    "muted": (206, 184, 196),
    "dim": (150, 126, 150),
    # the cast
    "accent": (96, 226, 180),       # mint  - the thief and main highlights
    "accent_dark": (20, 86, 76),
    "gold": (255, 201, 60),         # loot, keys, the vault, "selected"
    "gold_dark": (122, 84, 14),
    "red": (232, 74, 80),           # detection, alarm, guards chasing
    "red_dark": (98, 28, 42),
    "orange": (246, 140, 62),       # suspicion, warnings
    "green": (70, 200, 128),        # success, exit, energy
    "purple": (178, 118, 255),      # gems, cameras, search overlays
    "ink": (34, 22, 40),
    # the vault
    "floor_a": (247, 180, 130),
    "floor_b": (243, 172, 122),
    "restricted": (240, 128, 112),
    "restricted_line": (198, 84, 84),
    "wall": (28, 180, 142),
    "wall_top": (126, 236, 202),
    "door": (78, 92, 152),
    "locked": (226, 70, 76),
}

FONT_FILES = {
    # family -> (regular file, bold file)
    "ui": ("ChakraPetch-Medium.ttf", "ChakraPetch-Bold.ttf"),
    "light": ("ChakraPetch-Regular.ttf", "ChakraPetch-SemiBold.ttf"),
    # Headings.  This is Bangers with two digits redrawn: the 1 stands on a foot and the 7
    # has a bar through it.  In the original the two are the same slanted stroke, which is
    # no good for a door code.  (Bangers-Regular.ttf, the untouched font, is kept beside it.)
    "display": ("Bangers-ClearDigits.ttf", "Bangers-ClearDigits.ttf"),
    "comic": ("Bangers-ClearDigits.ttf", "Bangers-ClearDigits.ttf"),
    "bubble": ("ComicNeue-Bold.ttf", "ComicNeue-Bold.ttf"),
}
FALLBACK_FONTS = "segoeui,calibri,helveticaneue,arial,dejavusans"

_font_cache = {}
_font_keys = {}             # id(font) -> (size, bold, family): lets render_text ask for the same font, larger
_text_cache = {}
TEXT_CACHE_LIMIT = 2500


def get_font(size, bold=False, family="ui"):
    """Create (and remember) a font.  'family' is one of FONT_FILES."""
    key = (size, bold, family)
    if key not in _font_cache:
        _font_cache[key] = _load_font(size, bold, family)
        _font_keys[id(_font_cache[key])] = key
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
    _font_keys.clear()
    _text_cache.clear()


@hires.forgets
def clear_text_cache():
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
        def build(k=1.0):           # k: how many times larger than game size (see gui/hires.py)
            known = _font_keys.get(id(font))
            if k == 1.0 or known is None:
                return font.render(text, True, color)
            return get_font(round(known[0] * k), known[1], known[2]).render(text, True, color)
        image = hires.picture(build)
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
        surface.blit(hires.anchor(render_text(text, font, shadow), anchor), (rect.x, rect.y + 2))
    if alpha is not None and alpha < 255:
        image = image.copy()
        image.set_alpha(max(0, int(alpha)))
    surface.blit(hires.anchor(image, anchor), rect)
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
