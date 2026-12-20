"""
widgets.py - Small reusable pieces: buttons, panels, bars and backgrounds.
"""

import math

import pygame

from gui.theme import COLORS, WINDOW_WIDTH, WINDOW_HEIGHT, get_font, draw_text

DASH = "-"                      # shown where there is no real value yet
AWAITING = "Awaiting AI Integration"
ALERT_COLORS = [COLORS["green"], COLORS["orange"], COLORS["red"]]


class Button:
    """A clickable button.  'action' is a short string the screen understands."""

    def __init__(self, label, action, rect, enabled=True, active=False, font_size=17):
        self.label = label
        self.action = action
        self.rect = pygame.Rect(rect)
        self.enabled = enabled
        self.active = active            # True = shown as the chosen option
        self.font_size = font_size

    def draw(self, screen, selected=False, primary=False):
        text = COLORS["text"]
        fill, border = COLORS["panel_light"], COLORS["border"]
        if not self.enabled:
            fill, text = COLORS["panel"], COLORS["muted"]
        elif selected:
            fill, border, text = COLORS["accent"], COLORS["accent"], (6, 20, 26)
        elif self.active:
            fill, border = (18, 62, 76), COLORS["accent"]
        elif primary:
            border = COLORS["accent"]
        pygame.draw.rect(screen, fill, self.rect, border_radius=8)
        pygame.draw.rect(screen, border, self.rect, 1, border_radius=8)
        draw_text(screen, self.label, get_font(self.font_size, True), text,
                  self.rect.center, "center", max_width=self.rect.width - 12)


def draw_background(screen):
    """Dark background with a faint grid."""
    screen.fill(COLORS["background"])
    grid_color = (15, 20, 29)
    for x in range(0, WINDOW_WIDTH, 40):
        pygame.draw.line(screen, grid_color, (x, 0), (x, WINDOW_HEIGHT))
    for y in range(0, WINDOW_HEIGHT, 40):
        pygame.draw.line(screen, grid_color, (0, y), (WINDOW_WIDTH, y))


def draw_panel(screen, rect, title="", tag="", accent=None):
    """
    A framed box with an optional title (left) and tag (right).
    Returns the rectangle left over for the content.
    """
    rect = pygame.Rect(rect)
    pygame.draw.rect(screen, COLORS["panel"], rect, border_radius=10)
    pygame.draw.rect(screen, COLORS["border"], rect, 1, border_radius=10)
    if not title:
        return rect.inflate(-20, -16)
    color = accent or COLORS["accent"]
    pygame.draw.rect(screen, color, (rect.x + 10, rect.y + 9, 4, 13), border_radius=2)
    title_box = draw_text(screen, title.upper(), get_font(13, True), COLORS["text"],
                          (rect.x + 20, rect.y + 7))
    if tag:
        draw_text(screen, tag, get_font(12), COLORS["muted"], (rect.right - 10, rect.y + 8),
                  "topright", max_width=rect.right - 22 - title_box.right)
    return pygame.Rect(rect.x + 12, rect.y + 28, rect.width - 24, rect.height - 34)


def draw_rows(screen, area, rows, line_height=20, label_width=None):
    """
    Draw "label ..... value" lines.  Each row is (label, value) or
    (label, value, colour).
    """
    for index, row in enumerate(rows):
        label, value = row[0], row[1]
        color = row[2] if len(row) > 2 else COLORS["text"]
        y = area.y + index * line_height
        draw_text(screen, label, get_font(14), COLORS["muted"], (area.x, y))
        if label_width is None:
            draw_text(screen, str(value), get_font(14, True), color, (area.right, y),
                      "topright", max_width=area.width - get_font(14).size(label)[0] - 10)
        else:
            draw_text(screen, str(value), get_font(14, True), color,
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
    for x in range(area.x, area.right - 5, 12):
        pygame.draw.line(screen, COLORS["border"], (x, area.y), (x + 5, area.y))
        pygame.draw.line(screen, COLORS["border"], (x, area.bottom - 1), (x + 5, area.bottom - 1))
    for y in range(area.y, area.bottom - 5, 12):
        pygame.draw.line(screen, COLORS["border"], (area.x, y), (area.x, y + 5))
        pygame.draw.line(screen, COLORS["border"], (area.right - 1, y), (area.right - 1, y + 5))
    offset = 9 if detail else 0
    draw_text(screen, headline, get_font(14, True), COLORS["orange"],
              (area.centerx, area.centery - offset), "center", max_width=area.width - 10)
    if detail:
        draw_text(screen, detail, get_font(12), COLORS["muted"],
                  (area.centerx, area.centery + offset), "center", max_width=area.width - 10)


def draw_bar(screen, rect, ratio, color):
    rect = pygame.Rect(rect)
    pygame.draw.rect(screen, COLORS["panel_light"], rect, border_radius=6)
    fill = rect.copy()
    fill.width = max(0, int(rect.width * min(1.0, ratio)))
    if fill.width > 0:
        pygame.draw.rect(screen, color, fill, border_radius=6)
    pygame.draw.rect(screen, COLORS["border"], rect, 1, border_radius=6)


def energy_color(ratio):
    if ratio > 0.5:
        return COLORS["green"]
    return COLORS["orange"] if ratio > 0.25 else COLORS["red"]


def draw_alert_meter(screen, x, y, level):
    """Three little blocks that fill up with the alert level."""
    for index in range(3):
        block = pygame.Rect(x + index * 20, y, 16, 9)
        color = ALERT_COLORS[level] if index <= level else COLORS["panel_light"]
        pygame.draw.rect(screen, color, block, border_radius=3)


def pulse(time, speed=4.0):
    """A value that swings between 0 and 1, for gentle animations."""
    return (math.sin(time * speed) + 1) / 2
