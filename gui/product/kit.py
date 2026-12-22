"""
kit.py - The comic-book look shared by every campaign screen.

Colours, the sunburst backdrop, outlined text, chunky buttons and a loader for
the pictures in assets/art.  Everything is cached, so drawing a screen sixty
times a second costs almost nothing.
"""

import math
import os

import pygame

from gui import fx, hires
from gui.audio import audio
from gui.theme import ASSET_DIR, WINDOW_WIDTH, WINDOW_HEIGHT, get_font

ART_DIR = os.path.join(ASSET_DIR, "art")

INK = (34, 22, 40)
PLUM = (58, 36, 62)
PLUM_DARK = (38, 24, 46)
TEAL = (30, 104, 98)
TEAL_DARK = (20, 76, 74)
CREAM = (255, 240, 205)
PAPER = (247, 226, 180)
YELLOW = (255, 201, 60)
ORANGE = (244, 136, 60)
RED = (226, 70, 76)
GREEN = (60, 190, 120)
MINT = (120, 230, 180)
PINK = (238, 96, 150)
PURPLE = (150, 110, 220)
BLUE = (80, 170, 240)
WHITE = (255, 255, 255)
GREY = (150, 140, 150)

reduced = False             # the "reduced effects" setting: no flashes, flicker or pulsing
_cache = {}
_texts = {}                 # rendered lines of text; emptied when it grows past TEXT_LIMIT
TEXT_LIMIT = 1500           # countdowns and counters make new lines all the time


def remember(key, build):
    if key not in _cache:
        _cache[key] = build()
    return _cache[key]


@hires.forgets
def clear_cache():
    _cache.clear()
    _texts.clear()


# -- pictures -------------------------------------------------------------------
def picture(name, height=None, flip=False, width=None):
    """A picture from assets/art (for example "crew/faiq_pose"), scaled and cached.
    A missing file gives a small placeholder so the game still runs."""
    def build():
        path = os.path.join(ART_DIR, *name.split("/"))
        path += "" if os.path.splitext(path)[1] else ".png"
        try:
            image = pygame.image.load(path)
            image = image.convert_alpha() if pygame.display.get_surface() else image
        except (pygame.error, FileNotFoundError, OSError):
            image = pygame.Surface((48, 48), pygame.SRCALPHA)
            pygame.draw.circle(image, PINK, (24, 24), 20)
        scale = (height / image.get_height()) if height else ((width / image.get_width()) if width else 1.0)

        def sized(k):               # the file reduced to 'height', drawn k times larger (see gui/hires.py)
            size = (max(1, round(image.get_width() * scale * k)), max(1, round(image.get_height() * scale * k)))
            scaled = image if size == image.get_size() else pygame.transform.smoothscale(image, size)
            return pygame.transform.flip(scaled, True, False) if flip else scaled
        return hires.picture(sized)
    return remember(("pic", name, height, width, flip), build)


def dimmed(name, height):
    """The same picture, darkened (for locked things)."""
    def build():
        dark = picture(name, height).copy()
        dark.fill((40, 30, 50, 255), special_flags=pygame.BLEND_RGBA_MULT)
        return dark
    return remember(("dim", name, height), build)


# -- text -----------------------------------------------------------------------
def font(size, family="ui", bold=True):
    return get_font(size, bold, family)


def text(surface, words, size, colour, position, anchor="center", family="ui",
         outline=None, shadow=None, bold=True):
    """Draw one line.  'outline' and 'shadow' are colours (or None)."""
    def build(k=1.0):               # k: how many times larger than game size (see gui/hires.py)
        face = font(round(size * k), family, bold)
        body = face.render(str(words), True, colour)
        pad = round(3 * k) if outline else 0
        drop = round(max(2, size // 12) * k) if shadow else 0
        image = pygame.Surface((body.get_width() + pad * 2 + drop, body.get_height() + pad * 2 + drop),
                               pygame.SRCALPHA)
        # Where each copy of the words is stamped: all the way round a circle for an
        # outline (an even, round edge), or just in place when there is none.
        ring = [(round(math.cos(math.tau * step / 16) * pad), round(math.sin(math.tau * step / 16) * pad))
                for step in range(16)] if outline else [(0, 0)]
        if shadow:                  # the shape slid down and right a pixel at a time: one solid block of depth
            dark = face.render(str(words), True, shadow)
            for slide in range(1, drop + 1):
                for dx, dy in ring:
                    image.blit(dark, (pad + dx + slide, pad + dy + slide))
        if outline:
            edge = face.render(str(words), True, outline)
            for dx, dy in ring:
                image.blit(edge, (pad + dx, pad + dy))
        image.blit(body, (pad, pad))
        return image
    key = (words, size, colour, family, outline, shadow, bold)
    if key not in _texts:
        if len(_texts) >= TEXT_LIMIT:
            _texts.clear()
        _texts[key] = hires.picture(build)
    image = _texts[key]
    rect = image.get_rect(**{anchor: position})
    if surface is not None:
        surface.blit(hires.anchor(image, anchor), rect)
    return rect


def fit_size(words, size, width, family="ui", bold=True, smallest=None, pad=0):
    """The largest type, from 'size' down, at which the words are no wider than 'width'.
    It stops at 'smallest' (two thirds of the size unless given)."""
    floor = smallest or max(9, size * 2 // 3)
    while size > floor and font(size, family, bold).size(str(words))[0] + pad > width:
        size -= 1
    return size


def fitted(surface, words, size, colour, position, anchor="center", width=WINDOW_WIDTH, family="ui",
           outline=None, shadow=None, bold=True, smallest=None):
    """One line that stays inside 'width': the type is made a little smaller until the words
    fit.  Use it wherever the words change (a name, a number, a sentence from a list) and the
    room for them does not."""
    pad = (6 if outline else 0) + (max(2, size // 12) if shadow else 0)
    size = fit_size(words, size, width, family, bold, smallest, pad)
    return text(surface, words, size, colour, position, anchor, family, outline, shadow, bold)


def fit_picture(name, width, height, flip=False):
    """The picture as tall as 'height', or smaller if that would make it wider than 'width'."""
    image = picture(name, height, flip=flip)
    return image if image.get_width() <= width else picture(name, width=width, flip=flip)


def title(surface, words, size, position, colour=YELLOW, anchor="center"):
    return text(surface, words, size, colour, position, anchor, family="comic", outline=INK, shadow=INK)


def wrap(words, size, width, family="ui", bold=True):
    face = font(size, family, bold)
    lines, line = [], ""
    for word in str(words).split():
        trial = (line + " " + word).strip()
        if face.size(trial)[0] <= width or not line:
            line = trial
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def paragraph(surface, words, size, colour, rect, family="ui", line_gap=6, anchor="topleft", bold=True):
    """Wrapped text inside rect.  Returns the y below the last line."""
    rect = pygame.Rect(rect)
    y = rect.y
    for line in wrap(words, size, rect.width, family, bold):
        x = rect.centerx if anchor == "midtop" else rect.x
        text(surface, line, size, colour, (x, y), anchor, family, bold=bold)
        y += font(size, family, bold).get_linesize() + line_gap - 4
    return y


# -- shapes ---------------------------------------------------------------------
def sunburst(colour=TEAL, dark=None):
    """The striped comic backdrop, the size of the window."""
    def build():
        dark_colour = dark or tuple(max(0, c - 22) for c in colour)
        image = hires.Layer((WINDOW_WIDTH, WINDOW_HEIGHT))
        image.fill(colour)
        centre = (WINDOW_WIDTH // 2, WINDOW_HEIGHT // 2 - 40)
        rays = 28
        reach = 1100
        # The rays are turned by half a ray.  Without that, four of their edges lie
        # exactly level and upright through the middle of the screen and read as
        # the sides of a box drawn behind the text.
        turn = math.tau / rays / 2
        for ray in range(0, rays, 2):
            a1 = turn + math.tau * ray / rays
            a2 = turn + math.tau * (ray + 1) / rays
            pygame.draw.polygon(image, dark_colour, [
                centre, (centre[0] + math.cos(a1) * reach, centre[1] + math.sin(a1) * reach),
                (centre[0] + math.cos(a2) * reach, centre[1] + math.sin(a2) * reach)])
        dots = hires.Layer((WINDOW_WIDTH, WINDOW_HEIGHT), pygame.SRCALPHA)
        for y in range(0, WINDOW_HEIGHT, 14):
            for x in range((y // 14 % 2) * 7, WINDOW_WIDTH, 14):
                pygame.draw.circle(dots, (0, 0, 0, 16), (x, y), 2)
        image.blit(dots, (0, 0))
        # A little darker towards the corners.  fx.vignette grows smoothly with the
        # distance from the middle (an oval).  This used to be twelve rectangles laid
        # inside each other, and their edges showed as a faint box round whatever
        # stood in the middle of the screen.
        image.blit(fx.vignette((WINDOW_WIDTH, WINDOW_HEIGHT), 84), (0, 0))
        return image
    return remember(("burst", colour, dark), build)


def panel(surface, rect, fill=CREAM, edge=INK, radius=18, drop=6, width=4):
    """A card: a rounded box with an ink outline, standing on a dark base ('drop' pixels of it show).
    Both are smooth-edged pictures (fx.smooth_box), built once for each size and colour."""
    rect = pygame.Rect(rect)
    if drop:
        surface.blit(fx.smooth_box(rect.size, edge, radius=radius), rect.move(0, drop))
    surface.blit(fx.smooth_box(rect.size, fill, edge, radius, width), rect)


def shade(surface, alpha=150, colour=(20, 12, 28)):
    veil = remember(("veil", colour), lambda: hires.Layer((WINDOW_WIDTH, WINDOW_HEIGHT)))
    veil.fill(colour)
    veil.set_alpha(alpha)
    surface.blit(veil, (0, 0))


def stars(surface, count, centre, size=22, gap=6, total=3):
    width = total * size * 2 + (total - 1) * gap
    x = centre[0] - width // 2 + size
    for index in range(total):
        star(surface, (x, centre[1]), size, YELLOW if index < count else (120, 100, 120))
        x += size * 2 + gap


def star(surface, centre, size, colour):
    points = []
    for corner in range(10):
        radius = size if corner % 2 == 0 else size * 0.45
        angle = -math.pi / 2 + corner * math.pi / 5
        points.append((centre[0] + math.cos(angle) * radius, centre[1] + math.sin(angle) * radius))
    pygame.draw.polygon(surface, colour, points)
    pygame.draw.polygon(surface, INK, points, 3)


def heart(surface, centre, size, full=True):
    x, y = centre
    colour = RED if full else (90, 70, 90)
    pygame.draw.circle(surface, INK, (x - size // 2, y - size // 4), size // 2 + 3)
    pygame.draw.circle(surface, INK, (x + size // 2, y - size // 4), size // 2 + 3)
    pygame.draw.polygon(surface, INK, [(x - size - 3, y - 1), (x + size + 3, y - 1), (x, y + size + 3)])
    pygame.draw.circle(surface, colour, (x - size // 2, y - size // 4), size // 2)
    pygame.draw.circle(surface, colour, (x + size // 2, y - size // 4), size // 2)
    pygame.draw.polygon(surface, colour, [(x - size, y), (x + size, y), (x, y + size)])


def bar(surface, rect, share, colour, back=(60, 44, 66)):
    rect = pygame.Rect(rect)
    pygame.draw.rect(surface, INK, rect.inflate(6, 6), border_radius=rect.height)
    pygame.draw.rect(surface, back, rect, border_radius=rect.height)
    if share > 0:
        fill = pygame.Rect(rect.x, rect.y, max(rect.height, int(rect.width * min(1.0, share))), rect.height)
        pygame.draw.rect(surface, colour, fill, border_radius=rect.height)


# -- buttons ----------------------------------------------------------------------
class Button:
    def __init__(self, label, action, rect, size=26, enabled=True, hint=None, primary=False):
        self.label = label
        self.action = action
        self.rect = pygame.Rect(rect)
        self.size = size
        self.enabled = enabled
        self.hint = hint
        self.primary = primary

    def draw(self, surface, selected=False, pressed=False):
        rect = self.rect.move(0, 3 if pressed else 0)
        fill = YELLOW if (selected and self.enabled) or self.primary and selected else CREAM
        if self.primary and not selected:
            fill = (255, 222, 130)
        if not self.enabled:
            fill = (150, 136, 140)
        panel(surface, rect, fill, radius=12, drop=6 - (rect.y - self.rect.y), width=3)     # smooth edges
        colour = INK if self.enabled else (92, 80, 90)
        text(surface, self.label, self.size, colour, rect.center, family="comic")
        if self.hint:
            text(surface, self.hint, 13, colour, (rect.right - 12, rect.centery), "midright")


class Screen:
    """Base for the campaign screens: buttons with mouse, arrows and Enter."""
    music = "menu"
    mute_key = True
    backdrop = TEAL

    def __init__(self, app):
        self.app = app
        self.buttons = []
        self.selected = 0
        self.time = 0.0

    @property
    def progress(self):
        return self.app.progress

    def handle_event(self, event):
        if event.type == pygame.MOUSEMOTION:
            for index, button in enumerate(self.buttons):
                if button.enabled and button.rect.collidepoint(event.pos) and index != self.selected:
                    self.selected = index
                    audio.play("ui_hover")
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for index, button in enumerate(self.buttons):
                if button.enabled and button.rect.collidepoint(event.pos):
                    self.selected = index
                    self.choose(button.action)
                    return
            self.on_click(event.pos)
        elif event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                audio.play("ui_back")
                self.on_escape()
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE) and self.buttons:
                button = self.buttons[self.selected % len(self.buttons)]
                if button.enabled:
                    self.choose(button.action)
            elif event.key in (pygame.K_UP, pygame.K_LEFT, pygame.K_w, pygame.K_a):
                self.step_selection(-1)
            elif event.key in (pygame.K_DOWN, pygame.K_RIGHT, pygame.K_s, pygame.K_d, pygame.K_TAB):
                self.step_selection(1)
            else:
                self.on_key(event.key)

    def step_selection(self, direction):
        if not self.buttons:
            return
        for _try in range(len(self.buttons)):
            self.selected = (self.selected + direction) % len(self.buttons)
            if self.buttons[self.selected].enabled:
                break
        audio.play("ui_hover")

    def choose(self, action):
        audio.play("ui_confirm" if action not in ("back",) else "ui_back")
        self.on_action(action)

    def on_action(self, action):
        pass

    def on_escape(self):
        self.on_action("back")

    def on_key(self, key):
        pass

    def on_click(self, position):
        pass

    def update(self, dt):
        self.time += dt

    def draw(self, surface):
        surface.blit(sunburst(self.backdrop), (0, 0))
        self.draw_buttons(surface)

    def draw_buttons(self, surface):
        for index, button in enumerate(self.buttons):
            button.draw(surface, selected=(index == self.selected))

    def back_button(self):
        return Button("BACK", "back", (24, 22, 110, 42), size=22)
