"""
menu.py - The pop-up menu used for pause and mission-end screens.

handle_event() returns the action string of the chosen button, otherwise None.
"""

import time

import pygame

from gui import fx
from gui.audio import audio
from gui.theme import COLORS, WINDOW_WIDTH, WINDOW_HEIGHT, get_font, draw_text, mix_colors
from gui.widgets import Button, draw_corner_marks


class ButtonMenu:
    """A centred panel: title, text lines and a vertical list of buttons."""

    def __init__(self, title, buttons, subtitle="", lines=None, title_color=None, stamp=""):
        self.title = title
        self.subtitle = subtitle
        self.lines = lines or []
        self.title_color = title_color or COLORS["text"]
        self.stamp = stamp              # small label above the title, e.g. "MISSION REPORT"
        self.selected = 0
        self.opened = time.perf_counter()

        width, height, gap = 340, 44, 10
        header = 132 + len(self.lines) * 28
        total = header + len(buttons) * (height + gap) + 34
        self.panel_rect = pygame.Rect(0, 0, 520, total)
        self.panel_rect.center = (WINDOW_WIDTH // 2, WINDOW_HEIGHT // 2)
        top = self.panel_rect.y + header + 12
        left = self.panel_rect.centerx - width // 2
        self.buttons = [Button(label, action, (left, top + i * (height + gap), width, height))
                        for i, (label, action) in enumerate(buttons)]

    def handle_event(self, event):
        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_UP, pygame.K_w):
                self._move(-1)
            elif event.key in (pygame.K_DOWN, pygame.K_s):
                self._move(1)
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                audio.play("ui_click")
                return self.buttons[self.selected].action
        elif event.type == pygame.MOUSEMOTION:
            for index, button in enumerate(self.buttons):
                if button.rect.collidepoint(event.pos) and index != self.selected:
                    self.selected = index
                    audio.play("ui_hover")
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for button in self.buttons:
                if button.rect.collidepoint(event.pos):
                    audio.play("ui_click")
                    return button.action
        return None

    def _move(self, step):
        self.selected = (self.selected + step) % len(self.buttons)
        audio.play("ui_hover")

    def draw(self, screen):
        age = time.perf_counter() - self.opened
        appear = fx.ease_out(age / 0.28)
        # Dim whatever is behind the panel
        dim = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT), pygame.SRCALPHA)
        dim.fill((4, 6, 12, int(190 * appear)))
        screen.blit(dim, (0, 0))
        if self.title_color not in (COLORS["text"], COLORS["accent"]):   # an ending: tint the edges
            fx.blit_vignette(screen, (0, 0), (WINDOW_WIDTH, WINDOW_HEIGHT), self.title_color,
                             34 * appear)

        panel = self.panel_rect.move(0, int((1 - appear) * 26))
        shift = panel.y - self.panel_rect.y
        fx.draw_shadow(screen, panel, 8, 26, 170)
        body = pygame.Surface(panel.size, pygame.SRCALPHA)
        body.blit(fx.vertical_gradient(panel.size, (20, 28, 46, 250), (9, 13, 23, 250)), (0, 0))
        screen.blit(body, panel.topleft)
        pygame.draw.rect(screen, mix_colors(COLORS["border"], self.title_color, 0.45), panel, 1)
        pygame.draw.rect(screen, self.title_color, (panel.x, panel.y, panel.width, 3))
        draw_corner_marks(screen, panel.inflate(12, 12), self.title_color, 14)

        draw_text(screen, self.stamp or "GRAND THEFT ALGORITHM", get_font(12, True),
                  mix_colors(self.title_color, COLORS["muted"], 0.5), (panel.x + 32, panel.y + 24))
        fx.blit_glow(screen, (panel.x + 150, panel.y + 70), 120, self.title_color, 26)
        draw_text(screen, self.title, get_font(58, False, "display"), self.title_color,
                  (panel.x + 30, panel.y + 40), max_width=panel.width - 60)
        draw_text(screen, self.subtitle, get_font(15), COLORS["muted"],
                  (panel.x + 32, panel.y + 104), max_width=panel.width - 64)
        for index, line in enumerate(self.lines):
            y = panel.y + 138 + index * 28
            label, _, value = line.partition(":")
            draw_text(screen, label.strip().upper(), get_font(13, True), COLORS["muted"],
                      (panel.x + 32, y + 2))
            draw_text(screen, value.strip(), get_font(17, True), COLORS["text"],
                      (panel.right - 32, y), "topright")
            pygame.draw.line(screen, (30, 40, 60), (panel.x + 32, y + 24), (panel.right - 32, y + 24))
        for index, button in enumerate(self.buttons):
            moved = button.rect
            button.rect = moved.move(0, shift)              # draw at the sliding position
            button.draw(screen, index == self.selected, primary=(index == 0))
            button.rect = moved
