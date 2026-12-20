"""
menu.py - The pop-up menu used for pause and mission-end screens.

handle_event() returns the action string of the chosen button, otherwise None.
"""

import pygame

from gui.theme import COLORS, WINDOW_WIDTH, WINDOW_HEIGHT, get_font, draw_text
from gui.widgets import Button


class ButtonMenu:
    """A centred panel: title, text lines and a vertical list of buttons."""

    def __init__(self, title, buttons, subtitle="", lines=None, title_color=None):
        self.title = title
        self.subtitle = subtitle
        self.lines = lines or []
        self.title_color = title_color or COLORS["text"]
        self.selected = 0

        width, height, gap = 320, 48, 12
        header = 120 + len(self.lines) * 28
        total = header + len(buttons) * (height + gap) + 40
        self.panel_rect = pygame.Rect(0, 0, 500, total)
        self.panel_rect.center = (WINDOW_WIDTH // 2, WINDOW_HEIGHT // 2)
        top = self.panel_rect.y + header + 12
        left = self.panel_rect.centerx - width // 2
        self.buttons = [Button(label, action, (left, top + i * (height + gap), width, height))
                        for i, (label, action) in enumerate(buttons)]

    def handle_event(self, event):
        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_UP, pygame.K_w):
                self.selected = (self.selected - 1) % len(self.buttons)
            elif event.key in (pygame.K_DOWN, pygame.K_s):
                self.selected = (self.selected + 1) % len(self.buttons)
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                return self.buttons[self.selected].action
        elif event.type == pygame.MOUSEMOTION:
            for index, button in enumerate(self.buttons):
                if button.rect.collidepoint(event.pos):
                    self.selected = index
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for button in self.buttons:
                if button.rect.collidepoint(event.pos):
                    return button.action
        return None

    def draw(self, screen):
        # Dim whatever is behind the panel
        dim = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT), pygame.SRCALPHA)
        dim.fill((6, 8, 12, 190))
        screen.blit(dim, (0, 0))

        panel = self.panel_rect
        pygame.draw.rect(screen, COLORS["panel"], panel, border_radius=14)
        pygame.draw.rect(screen, COLORS["border"], panel, 1, border_radius=14)
        pygame.draw.rect(screen, self.title_color, (panel.x + 30, panel.y + 28, 44, 4))
        draw_text(screen, self.title, get_font(36, True), self.title_color,
                  (panel.x + 30, panel.y + 42))
        draw_text(screen, self.subtitle, get_font(16), COLORS["muted"],
                  (panel.x + 30, panel.y + 90), max_width=panel.width - 60)
        for index, line in enumerate(self.lines):
            draw_text(screen, line, get_font(17), COLORS["text"],
                      (panel.x + 30, panel.y + 124 + index * 28))
        for index, button in enumerate(self.buttons):
            button.draw(screen, index == self.selected, primary=(index == 0))
