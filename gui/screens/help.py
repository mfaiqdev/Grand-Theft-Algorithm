"""help.py - The "How to play" page: objective, controls, modes and symbols."""

import pygame

from environment.vault import LOCKED_DOOR
from gui.renderer import (
    draw_thief, draw_guard, draw_camera, draw_key, draw_door, draw_padlock,
    draw_gold, draw_gem, draw_energy_cell, draw_exit,
)
from gui.screens.base import Screen
from gui.theme import COLORS, get_font, draw_text
from gui.widgets import Button, draw_background, draw_panel, draw_lines

OBJECTIVE = [
    "1.  Find the KEY.",
    "2.  Use it on a locked door (red) to enter the vault.",
    "3.  Steal at least one piece of LOOT.",
    "4.  Run to the EXIT.",
]
CONTROLS = [
    "W A S D / Arrows - move (Human vs AI)",
    "Space - stand still (Human vs AI)",
    "P or Esc - pause          R - restart",
    "G - GlassBrain on / off: watch A* plan",
    "F1 - show detection tiles          F11 - fullscreen",
]
RULES = [
    "Guards and cameras see in a cone of light.",
    "Being seen raises the ALERT. Guards then hunt you.",
    "A guard on or next to your tile catches you.",
    "Every step costs ENERGY (more while carrying loot).",
    "Energy cells restore energy. Run out and you lose.",
]
MODES = [
    "Human vs AI - you play, then the AI thief plays the same vault.",
    "AI vs AI - learning thief against learning security.",
    "Algorithm Race - four separate runs of one vault.",
    "Vaults: the fixed demo map, or a generated map from a seed.",
]


class HelpScreen(Screen):
    def __init__(self, app, previous):
        super().__init__(app)
        self.previous = previous          # the screen "Back" returns to
        self.buttons = [Button("Back", "back", (540, 654, 200, 46))]

    def on_action(self, action):
        self.app.show(self.previous)

    def on_escape(self):
        self.app.show(self.previous)

    def draw(self, surface):
        draw_background(surface)
        draw_text(surface, "How to play", get_font(36, True), COLORS["text"], (40, 24))
        self._text_panel(surface, (40, 88, 416, 138), "Objective", OBJECTIVE)
        self._text_panel(surface, (40, 238, 416, 160), "Controls", CONTROLS)
        self._text_panel(surface, (40, 410, 416, 160), "Rules", RULES)
        self._text_panel(surface, (472, 88, 440, 138), "Modes", MODES)
        self._draw_legend(surface, (928, 88, 312, 482))
        self.draw_buttons(surface)

    def _text_panel(self, surface, rect, title, lines):
        area = draw_panel(surface, rect, title)
        draw_lines(surface, area, lines, COLORS["text"], 24, 15)

    def _draw_legend(self, surface, rect):
        area = draw_panel(surface, rect, "Legend")
        size = 40
        entries = [
            ("Thief", lambda x, y: draw_thief(surface, x, y, size)),
            ("Guard", lambda x, y: draw_guard(surface, x, y, size)),
            ("Security camera", lambda x, y: draw_camera(surface, x, y, size)),
            ("Key", lambda x, y: draw_key(surface, x, y, size)),
            ("Locked door", lambda x, y: self._locked_door(surface, x, y)),
            ("Loot (gold, gems)", lambda x, y: self._loot(surface, x, y)),
            ("Energy cell", lambda x, y: draw_energy_cell(surface, x, y, size)),
            ("Exit", lambda x, y: draw_exit(
                surface, pygame.Rect(x - 20, y - 20, 40, 40), True, 0.5)),
        ]
        for index, (label, draw_icon) in enumerate(entries):
            y = area.y + 30 + index * 54
            draw_icon(area.x + 30, y)
            draw_text(surface, label, get_font(16), COLORS["text"], (area.x + 72, y), "midleft")

    def _locked_door(self, surface, x, y):
        draw_door(surface, pygame.Rect(x - 20, y - 20, 40, 40), True, LOCKED_DOOR)
        draw_padlock(surface, x, y, 40)

    def _loot(self, surface, x, y):
        draw_gold(surface, x - 11, y, 34)
        draw_gem(surface, x + 12, y, 34)
