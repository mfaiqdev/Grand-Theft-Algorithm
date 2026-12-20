"""main_menu.py - The title screen."""

import pygame

from environment.vault import Vault
from gui.screens.base import (
    Screen, MODE_HUMAN_VS_AI, MODE_AI_VS_AI, MODE_RACE,
)
from gui.theme import COLORS, WINDOW_HEIGHT, get_font, draw_text
from gui.widgets import Button, draw_background, draw_panel, draw_lines

DESCRIPTIONS = {
    MODE_HUMAN_VS_AI: [
        "You play the thief, then the AI thief attempts",
        "the same vault under the same starting security.",
        "Ends with a side-by-side comparison.",
    ],
    MODE_AI_VS_AI: [
        "Learning Thief against Learning Security,",
        "with no human input.",
    ],
    MODE_RACE: [
        "BFS, A*, Greedy and the Learning Thief",
        "side by side on four copies of one vault.",
    ],
    "help": ["Rules, controls and what the map symbols mean."],
    "quit": ["Close the game."],
}


class MainMenuScreen(Screen):
    def __init__(self, app):
        super().__init__(app)
        entries = [("Human vs AI", MODE_HUMAN_VS_AI), ("AI vs AI", MODE_AI_VS_AI),
                   ("Algorithm Race", MODE_RACE), ("How to Play", "help"), ("Quit", "quit")]
        self.buttons = [Button(label, action, (90, 300 + i * 64, 340, 50), font_size=19)
                        for i, (label, action) in enumerate(entries)]
        self.vault = Vault()

    def on_action(self, action):
        if action == "quit":
            self.app.quit()
        elif action == "help":
            self.app.show_help(self)
        else:
            self.app.show_setup(action)

    def draw(self, surface):
        draw_background(surface)
        pygame.draw.rect(surface, COLORS["accent"], (90, 96, 56, 4))
        draw_text(surface, "COUNTERPLAY", get_font(64, True), COLORS["text"], (88, 116))
        draw_text(surface, "Where AI Takes on AI", get_font(24), COLORS["accent"], (90, 200))
        draw_text(surface, "Steal the loot. Beat the security. Escape.", get_font(16),
                  COLORS["muted"], (90, 244))
        self.draw_buttons(surface)

        self._draw_blueprint(surface, 640, 150, 20)
        action = self.buttons[self.selected].action
        title = self.buttons[self.selected].label
        area = draw_panel(surface, (632, 500, 576, 112), title)
        draw_lines(surface, area, DESCRIPTIONS[action], COLORS["muted"], 22, 15)

        draw_text(surface, "UP / DOWN to choose   ENTER to confirm   F11 fullscreen",
                  get_font(13), COLORS["muted"], (90, WINDOW_HEIGHT - 52))
        draw_text(surface, "DSA + AI Semester Project  |  Group 9", get_font(13),
                  COLORS["muted"], (90, WINDOW_HEIGHT - 30))

    def _draw_blueprint(self, surface, left, top, tile):
        """A small decorative picture of the demo vault's walls."""
        vault = self.vault
        for y in range(vault.height):
            for x in range(vault.width):
                rect = pygame.Rect(left + x * tile, top + y * tile, tile, tile)
                if vault.is_wall(x, y):
                    pygame.draw.rect(surface, (30, 40, 58), rect)
                elif vault.is_restricted(x, y):
                    pygame.draw.rect(surface, (34, 20, 28), rect)
        marks = [(vault.start, COLORS["accent"]), (vault.exit_pos, COLORS["green"]),
                 (vault.locked_door_positions()[0], COLORS["red"])]
        for (x, y), color in marks:
            pygame.draw.circle(surface, color,
                               (left + x * tile + tile // 2, top + y * tile + tile // 2), 6)
        outline = pygame.Rect(left - 8, top - 8, vault.width * tile + 16,
                              vault.height * tile + 16)
        pygame.draw.rect(surface, COLORS["border"], outline, 1, border_radius=8)
