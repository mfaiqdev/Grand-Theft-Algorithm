"""help.py - The "How to play" page: objective, controls, rules, modes and symbols."""

import pygame

from environment.vault import LOCKED_DOOR
from gui.renderer import (
    draw_thief, draw_guard, draw_camera, draw_key, draw_door,
    draw_gold, draw_gem, draw_energy_cell, draw_exit,
)
from gui.screens.base import Screen
from gui.theme import COLORS, get_font, draw_text
from gui.widgets import Button, draw_background, draw_panel, draw_lines

OBJECTIVE = [
    ("1", "Find the KEY.", "gold"),
    ("2", "Use it on a locked door (red) to enter the vault.", "red"),
    ("3", "Steal at least one piece of LOOT.", "gold"),
    ("4", "Run to the EXIT.", "green"),
]
CONTROLS = [
    ("W A S D / Arrows", "walk the diagonals (see the compass)"),
    ("Space", "stand still (Human vs AI)"),
    ("P or Esc", "pause"),
    ("R", "restart"),
    ("G", "GlassBrain on / off: watch A* plan"),
    ("F1", "show detection tiles"),
    ("F11", "fullscreen"),
    ("M", "mute / unmute"),
]
RULES = [
    "W goes up-right, D down-right, S down-left, A up-left.",
    "Guards and cameras see in the outlined cone of light.",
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
        self.music = getattr(previous, "music", "menu")
        self.buttons = [Button("Back", "back", (540, 654, 200, 46))]

    def on_action(self, action):
        self.app.show(self.previous)

    def on_escape(self):
        self.app.show(self.previous)

    def draw(self, surface):
        draw_background(surface)
        draw_text(surface, "HOW TO PLAY", get_font(58, False, "display"), COLORS["text"], (40, 16))
        draw_text(surface, "Steal the loot. Beat the security. Escape.", get_font(15),
                  COLORS["accent"], (300, 44))
        self._draw_objective(surface, (40, 88, 416, 150))
        self._draw_controls(surface, (40, 250, 416, 220))
        self._text_panel(surface, (40, 482, 416, 164), "Rules", RULES)
        self._text_panel(surface, (472, 88, 440, 150), "Modes", MODES)
        self._draw_alerts(surface, (472, 250, 440, 382))
        self._draw_legend(surface, (928, 88, 312, 544))
        self.draw_buttons(surface)

    def _text_panel(self, surface, rect, title, lines):
        area = draw_panel(surface, rect, title)
        draw_lines(surface, area, lines, COLORS["text"], 20, 13)

    def _draw_objective(self, surface, rect):
        area = draw_panel(surface, rect, "Objective", "in this order", COLORS["gold"])
        for index, (number, text, color) in enumerate(OBJECTIVE):
            y = area.y + index * 27
            badge = pygame.Rect(area.x, y, 22, 22)
            pygame.draw.rect(surface, COLORS[color], badge, border_radius=4)
            draw_text(surface, number, get_font(14, True), COLORS["ink"], badge.center, "center")
            draw_text(surface, text, get_font(14), COLORS["text"], (area.x + 32, y + 3),
                      max_width=area.width - 34)

    def _draw_controls(self, surface, rect):
        area = draw_panel(surface, rect, "Controls")
        for index, (keys, action) in enumerate(CONTROLS):
            y = area.y + index * 22
            width = get_font(12, True).size(keys)[0] + 12
            box = pygame.Rect(area.x, y, width, 19)
            pygame.draw.rect(surface, (22, 30, 46), box, border_radius=3)
            pygame.draw.rect(surface, (58, 74, 104), box, 1, border_radius=3)
            draw_text(surface, keys, get_font(12, True), COLORS["text"], box.center, "center")
            draw_text(surface, action, get_font(13), COLORS["muted"], (area.x + 138, y + 2),
                      max_width=area.width - 140)

    def _draw_alerts(self, surface, rect):
        area = draw_panel(surface, rect, "Alert levels", "what security knows", COLORS["red"])
        levels = [
            ("CALM", "green", ["Nobody has seen you.", "Guards walk their patrol routes."]),
            ("SUSPICIOUS", "orange", ["Something was noticed.", "Guards move faster."]),
            ("ALARM", "red", ["You were seen. Guards hunt your last",
                              "known position. The Security AI can",
                              "lock a door or send a guard."]),
        ]
        y = area.y
        for name, color, lines in levels:
            height = 34 + len(lines) * 19
            box = pygame.Rect(area.x, y, area.width, height)
            pygame.draw.rect(surface, (14, 20, 32), box, border_radius=5)
            pygame.draw.rect(surface, COLORS[color], (box.x, box.y, 4, box.height),
                             border_top_left_radius=5, border_bottom_left_radius=5)
            draw_text(surface, name, get_font(15, True), COLORS[color], (box.x + 16, box.y + 8))
            for index, line in enumerate(lines):
                draw_text(surface, line, get_font(13), COLORS["muted"],
                          (box.x + 16, box.y + 30 + index * 19), max_width=box.width - 24)
            y += height + 10
        draw_lines(surface, pygame.Rect(area.x, y + 4, area.width, 80), [
            "The music follows the alert level:",
            "quiet while calm, tense when suspicious,",
            "driving during an alarm.",
        ], COLORS["dim"], 19, 13)

    def _draw_legend(self, surface, rect):
        area = draw_panel(surface, rect, "Legend")
        size = 40
        entries = [
            ("Thief (you, or the AI)", lambda x, y: draw_thief(surface, x, y, size)),
            ("Guard on patrol", lambda x, y: draw_guard(surface, x, y, size)),
            ("Guard chasing", lambda x, y: draw_guard(surface, x, y, size, chasing=True)),
            ("Security camera", lambda x, y: draw_camera(surface, x, y, size, (1, 0))),
            ("Key", lambda x, y: draw_key(surface, x, y, size)),
            ("Locked door", lambda x, y: draw_door(
                surface, pygame.Rect(x - 20, y - 20, 40, 40), True, LOCKED_DOOR)),
            ("Loot (gold, gems)", lambda x, y: self._loot(surface, x, y)),
            ("Energy cell", lambda x, y: draw_energy_cell(surface, x, y, size)),
            ("Exit", lambda x, y: draw_exit(
                surface, pygame.Rect(x - 20, y - 20, 40, 40), True, 0.5, self.time)),
        ]
        for index, (label, draw_icon) in enumerate(entries):
            y = area.y + 28 + index * 54
            pygame.draw.rect(surface, (14, 20, 32), (area.x, y - 25, area.width, 50),
                             border_radius=5)
            draw_icon(area.x + 34, y)
            draw_text(surface, label, get_font(14, True), COLORS["text"], (area.x + 76, y),
                      "midleft", max_width=area.width - 84)

    def _loot(self, surface, x, y):
        draw_gold(surface, x - 11, y, 32)
        draw_gem(surface, x + 12, y, 32)
