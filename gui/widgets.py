"""
widgets.py - Reusable interface pieces: buttons, panels, bars, meters.

Everything is drawn in the "Midnight Heist" style from theme.py, so a screen
that uses these pieces automatically matches the rest of the game.
"""

import math
import time

import pygame

from gui import fx
from gui.backdrop import still_city
from gui.theme import COLORS, get_font, draw_text, mix_colors

DASH = "-"                      # shown where there is no real value yet
AWAITING = "Awaiting AI Integration"
ALERT_COLORS = [COLORS["green"], COLORS["orange"], COLORS["red"]]

_panel_cache = {}


def _now():
    return time.perf_counter()


class Button:
    """A clickable button.  'action' is a short string the screen understands."""

    CUT = 9                         # size of the cut corners

    def __init__(self, label, action, rect, enabled=True, active=False, font_size=17,
                 icon=None, hint=""):
        self.label = label
        self.action = action
        self.rect = pygame.Rect(rect)
        self.enabled = enabled
        self.active = active            # True = shown as the chosen option
        self.font_size = font_size
        self.icon = icon                # optional function(surface, center, color)
        self.hint = hint                # small text on the right (e.g. a key name)
        self.glow = 0.0                 # 0 = resting, 1 = fully highlighted
        self._seen = _now()

    def _animate(self, selected):
        now = _now()
        dt = min(0.1, now - self._seen)
        self._seen = now
        self.glow = fx.approach(self.glow, 1.0 if selected else 0.0, 14.0, dt)
        return self.glow

    def draw(self, screen, selected=False, primary=False):
        """The comic button used everywhere: paper, an ink outline and a drop shadow."""
        glow = self._animate(selected and self.enabled)
        rect = self.rect
        ink = COLORS["ink"]
        text_color = ink
        if not self.enabled:
            fill, text_color = (136, 120, 132), (86, 72, 88)
        elif self.active:
            fill = COLORS["gold"]
        elif primary:
            fill = mix_colors((255, 224, 134), COLORS["gold"], round(glow * 8) / 8.0)
        else:
            fill = mix_colors(COLORS["paper"], COLORS["gold"], round(glow * 8) / 8.0)
        # Smooth-edged pictures (fx.smooth_box).  The glow moves in eight steps, so a
        # button has nine pictures at most instead of a new one for every shade.
        screen.blit(fx.smooth_box(rect.size, ink, radius=9), rect.move(0, 4))
        screen.blit(fx.smooth_box(rect.size, fill, ink, 9, 2), rect)
        font = get_font(self.font_size, True)
        center = [rect.centerx, rect.centery]
        room = rect.width - 16
        if self.icon is not None:
            self.icon(screen, (rect.x + 22, rect.centery), text_color)
            center[0] += 10
            room -= 30
        if self.hint:
            draw_text(screen, self.hint, get_font(11, True), mix_colors(text_color, fill, 0.35),
                      (rect.right - 10, rect.centery), "midright")
        draw_text(screen, self.label, font, text_color, center, "center", max_width=room)


class Slider:
    """A horizontal value from 0 to 1 that can be dragged or nudged with keys."""

    def __init__(self, label, key, rect, value):
        self.label = label
        self.key = key
        self.rect = pygame.Rect(rect)
        self.value = value
        self.dragging = False

    def track(self):
        return pygame.Rect(self.rect.x + 230, self.rect.centery - 4, self.rect.width - 310, 8)

    def set_from_x(self, x):
        track = self.track()
        self.value = fx.clamp((x - track.x) / track.width)

    def draw(self, screen, selected=False):
        rect = self.rect
        if selected:
            pygame.draw.rect(screen, (14, 30, 44), rect, border_radius=6)
            pygame.draw.rect(screen, COLORS["accent"], (rect.x, rect.y + 8, 3, rect.height - 16))
        draw_text(screen, self.label, get_font(18, True),
                  COLORS["text"] if selected else COLORS["muted"],
                  (rect.x + 20, rect.centery), "midleft")
        track = self.track()
        pygame.draw.rect(screen, (22, 30, 46), track, border_radius=4)
        filled = track.copy()
        filled.width = int(track.width * self.value)
        if filled.width > 0:
            pygame.draw.rect(screen, COLORS["accent"], filled, border_radius=4)
        knob = (track.x + filled.width, track.centery)
        fx.blit_glow(screen, knob, 18, COLORS["accent"], 90 if selected else 40)
        pygame.draw.circle(screen, (235, 245, 255), knob, 8)
        pygame.draw.circle(screen, COLORS["accent"], knob, 8, 2)
        draw_text(screen, str(int(round(self.value * 100))) + "%", get_font(17, True),
                  COLORS["text"], (rect.right - 16, rect.centery), "midright")


# ---------------------------------------------------------------------------
# Backgrounds and panels
# ---------------------------------------------------------------------------
def draw_background(screen):
    """The striped comic backdrop: the same one the campaign screens use."""
    from gui.product import kit                 # imported here: kit itself imports the theme
    screen.blit(kit.sunburst(kit.PLUM), (0, 0))


def _panel_picture(size):
    """The body of a panel: a soft dark gradient with a thin frame."""
    picture = _panel_cache.get(size)
    if picture is None:
        if len(_panel_cache) > 120:
            _panel_cache.clear()
        picture = pygame.Surface(size, pygame.SRCALPHA)
        pygame.draw.rect(picture, COLORS["panel"] + (246,), picture.get_rect(), border_radius=10)
        pygame.draw.rect(picture, COLORS["ink"], picture.get_rect(), 3, border_radius=10)
        _panel_cache[size] = picture
    return picture


def draw_corner_marks(screen, rect, color, length=10):
    """Small brackets on two corners, like a camera viewfinder."""
    rect = pygame.Rect(rect)
    x, y, right, bottom = rect.x, rect.y, rect.right - 1, rect.bottom - 1
    pygame.draw.lines(screen, color, False, [(x, y + length), (x, y), (x + length, y)], 2)
    pygame.draw.lines(screen, color, False,
                      [(right, bottom - length), (right, bottom), (right - length, bottom)], 2)


def draw_panel(screen, rect, title="", tag="", accent=None):
    """
    A framed box with an optional title (left) and tag (right).
    Returns the rectangle left over for the content.
    """
    rect = pygame.Rect(rect)
    screen.blit(_panel_picture(rect.size), rect.topleft)
    color = accent or COLORS["accent"]
    if not title:
        return rect.inflate(-20, -16)
    draw_corner_marks(screen, rect, color, 8)
    pygame.draw.polygon(screen, color, [(rect.x + 12, rect.y + 16), (rect.x + 16, rect.y + 11),
                                        (rect.x + 20, rect.y + 16), (rect.x + 16, rect.y + 21)])
    title_box = draw_text(screen, title.upper(), get_font(13, True), COLORS["text"],
                          (rect.x + 27, rect.y + 8))
    if tag:
        draw_text(screen, tag.upper(), get_font(11, True), mix_colors(color, COLORS["muted"], 0.45),
                  (rect.right - 12, rect.y + 10), "topright",
                  max_width=rect.right - 24 - title_box.right)
    pygame.draw.line(screen, COLORS["border"], (rect.x + 10, rect.y + 28), (rect.right - 11, rect.y + 28))
    return pygame.Rect(rect.x + 12, rect.y + 34, rect.width - 24, rect.height - 40)


def draw_rows(screen, area, rows, line_height=20, label_width=None):
    """
    Draw "label ..... value" lines.  Each row is (label, value) or
    (label, value, colour).
    """
    for index, row in enumerate(rows):
        label, value = row[0], row[1]
        color = row[2] if len(row) > 2 else COLORS["text"]
        y = area.y + index * line_height
        draw_text(screen, label, get_font(13), COLORS["muted"], (area.x, y))
        if label_width is None:
            draw_text(screen, str(value), get_font(13, True), color, (area.right, y),
                      "topright", max_width=area.width - get_font(13).size(label)[0] - 10)
        else:
            draw_text(screen, str(value), get_font(13, True), color,
                      (area.x + label_width, y), max_width=area.width - label_width)


def draw_lines(screen, area, lines, color=None, line_height=18, size=13):
    """Plain text lines; lines that do not fit in the area are left out."""
    color = color or COLORS["muted"]
    for index, line in enumerate(lines):
        y = area.y + index * line_height
        if y + line_height > area.bottom + 4:
            break
        draw_text(screen, line, get_font(size), color, (area.x, y), max_width=area.width)


def draw_placeholder(screen, area, headline=AWAITING, detail=""):
    """A dashed box marking a place that is reserved for a future component."""
    area = pygame.Rect(area)
    color = (44, 58, 84)
    for x in range(area.x, area.right - 5, 12):
        pygame.draw.line(screen, color, (x, area.y), (x + 5, area.y))
        pygame.draw.line(screen, color, (x, area.bottom - 1), (x + 5, area.bottom - 1))
    for y in range(area.y, area.bottom - 5, 12):
        pygame.draw.line(screen, color, (area.x, y), (area.x, y + 5))
        pygame.draw.line(screen, color, (area.right - 1, y), (area.right - 1, y + 5))
    offset = 9 if detail else 0
    draw_text(screen, headline, get_font(14, True), COLORS["orange"],
              (area.centerx, area.centery - offset), "center", max_width=area.width - 10)
    if detail:
        draw_text(screen, detail, get_font(12), COLORS["muted"],
                  (area.centerx, area.centery + offset), "center", max_width=area.width - 10)


def draw_bar(screen, rect, ratio, color, segments=0):
    """A progress bar.  With 'segments' it is cut into that many cells."""
    rect = pygame.Rect(rect)
    pygame.draw.rect(screen, (20, 27, 42), rect, border_radius=4)
    fill = rect.copy()
    fill.width = max(0, int(rect.width * fx.clamp(ratio)))
    if fill.width > 0:
        pygame.draw.rect(screen, color, fill, border_radius=4)
        pygame.draw.rect(screen, mix_colors(color, (255, 255, 255), 0.35),
                         (fill.x + 1, fill.y + 1, max(0, fill.width - 2), 2), border_radius=2)
    for index in range(1, segments):
        x = rect.x + rect.width * index // segments
        pygame.draw.line(screen, (9, 12, 20), (x, rect.y), (x, rect.bottom - 1), 2)
    pygame.draw.rect(screen, (46, 60, 88), rect, 1, border_radius=4)


def energy_color(ratio):
    if ratio > 0.5:
        return COLORS["green"]
    return COLORS["orange"] if ratio > 0.25 else COLORS["red"]


def draw_alert_meter(screen, x, y, level):
    """Three little blocks that fill up with the alert level."""
    for index in range(3):
        block = pygame.Rect(x + index * 20, y, 16, 9)
        color = ALERT_COLORS[level] if index <= level else (24, 32, 50)
        pygame.draw.rect(screen, color, block, border_radius=2)


def draw_alert_gauge(screen, rect, level, clock):
    """
    The big alert display: CALM / SUSPICIOUS / ALARM as three lamps.
    The lit lamp glows, and the alarm lamp flashes.
    """
    rect = pygame.Rect(rect)
    names = ("CALM", "SUSPICIOUS", "ALARM")
    width = (rect.width - 12) // 3
    for index, name in enumerate(names):
        cell = pygame.Rect(rect.x + index * (width + 6), rect.y, width, rect.height)
        lit = index == level
        color = ALERT_COLORS[index]
        if lit:
            beat = 0.55 + 0.45 * math.sin(clock * (11 if level == 2 else 4)) if level else 1.0
            fx.blit_glow(screen, cell.center, cell.width // 2 + 8, color, int(70 * beat))
            pygame.draw.rect(screen, mix_colors((16, 22, 34), color, 0.30 + 0.25 * beat), cell,
                             border_radius=4)
            pygame.draw.rect(screen, color, cell, 1, border_radius=4)
            draw_text(screen, name, get_font(12, True), (255, 255, 255), cell.center, "center")
        else:
            pygame.draw.rect(screen, (16, 22, 34), cell, border_radius=4)
            pygame.draw.rect(screen, (34, 46, 68), cell, 1, border_radius=4)
            draw_text(screen, name, get_font(12, True), COLORS["dim"], cell.center, "center")


def draw_chip(screen, text, position, color, anchor="topleft", size=12):
    """A small label in a rounded box.  Returns its rectangle."""
    font = get_font(size, True)
    width = font.size(text)[0] + 16
    box = pygame.Rect(0, 0, width, size + 10)
    setattr(box, anchor, position)
    pygame.draw.rect(screen, mix_colors((10, 14, 24), color, 0.16), box, border_radius=4)
    pygame.draw.rect(screen, mix_colors((10, 14, 24), color, 0.7), box, 1, border_radius=4)
    draw_text(screen, text, font, color, box.center, "center")
    return box


def draw_key_hint(screen, key, text, position):
    """'[G] GlassBrain' style hint.  Returns the x just after it."""
    font = get_font(11, True)
    width = font.size(key)[0] + 10
    box = pygame.Rect(position[0], position[1], width, 18)
    pygame.draw.rect(screen, (22, 30, 46), box, border_radius=3)
    pygame.draw.rect(screen, (56, 72, 102), box, 1, border_radius=3)
    draw_text(screen, key, font, COLORS["text"], box.center, "center")
    end = draw_text(screen, text, get_font(12), COLORS["muted"], (box.right + 6, box.y + 2))
    return end.right + 16


def pulse(time_value, speed=4.0):
    """A value that swings between 0 and 1, for gentle animations."""
    return (math.sin(time_value * speed) + 1) / 2
