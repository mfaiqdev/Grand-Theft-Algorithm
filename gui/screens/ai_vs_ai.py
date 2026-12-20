"""
ai_vs_ai.py - Mode 2: Learning Thief vs Learning Security (no human input).

The agents come from ai/controllers.py.  While they are not connected, the
screen shows the real starting state of the vault and reserved panels.  When a
thief controller exists, "Run Episode" lets it play.
"""

import pygame

from ai.controllers import create_ai_vs_ai_thief, create_security_controller
from environment.game import ALERT_NAMES
from environment.mission import current_objective
from environment.player import MAX_ENERGY
from environment.session import MissionRun
from gui.panels import draw_sentinel, draw_trap_detector
from gui.renderer import Renderer
from gui.screens.base import MODE_AI_VS_AI
from gui.screens.mission_screen import ModeScreen
from gui.screens.results import OUTCOME_TEXT, OUTCOME_COLORS
from gui.theme import COLORS
from gui.widgets import (
    DASH, AWAITING, ALERT_COLORS, draw_panel, draw_rows, draw_placeholder,
)

MAP_RECT = pygame.Rect(16, 64, 840, 480)


class AIvsAIScreen(ModeScreen):
    mode = MODE_AI_VS_AI

    def __init__(self, app, setup):
        super().__init__(app, setup)
        self.restart()

    def restart(self):
        self.security_controller = create_security_controller(self.setup)
        self.run = MissionRun(self.setup, create_ai_vs_ai_thief(self.setup),
                              self.security_controller)
        self.renderer = Renderer(self.run.game)
        self.popup = None
        self.paused = False
        self.running = False
        self.step_timer = 0.0
        self.glass.clear()
        self._make_buttons()

    def _make_buttons(self):
        label = "Stop" if self.running else "Run Episode"
        can_run = self.run.controller is not None and not self.run.over
        self.buttons = self.header_buttons([(label, "run", can_run), self.speed_button()])

    def renderers(self):
        return [self.renderer]

    def on_action(self, action):
        if action == "run":
            self.running = not self.running
            self._make_buttons()
        else:
            super().on_action(action)

    def start_glass_brain(self):
        self.glass.start(self.run.game)

    def update(self, dt):
        if self.paused:
            return
        self.glass.update(dt)
        self.show_search_on(self.renderer)
        self.renderer.update(dt)
        if not self.running:
            return
        self.step_timer += dt
        while self.step_timer >= self.step_interval and not self.run.over:
            self.step_timer -= self.step_interval
            self.renderer.handle_events(self.run.controller_step())
        if self.run.over:
            self.running = False
            self._make_buttons()

    def matchup_text(self):
        """The header line.  It says plainly which side is not connected yet."""
        text = "Learning Thief vs Learning Security"
        if self.run.controller is None:
            return text + "  |  " + AWAITING
        if self.security_controller is None:
            return text + "  |  Security: built-in rules for now"
        return text

    def draw(self, surface):
        connected = self.run.controller is not None
        self.draw_header(surface, self.matchup_text())
        self.draw_buttons(surface)
        self.renderer.draw_view(surface, MAP_RECT)
        if not connected:
            self.renderer.draw_banner(surface, MAP_RECT, AWAITING,
                                      "Showing the starting state of this vault")
        self._draw_episode(surface, (872, 64, 392, 158))
        self._draw_thief(surface, (872, 230, 392, 150))
        self._draw_security(surface, (872, 388, 392, 156))
        draw_sentinel(surface, (16, 556, 456, 154), self.run.log.entries)
        self.glass.draw(surface, (480, 556, 420, 154))
        draw_trap_detector(surface, (908, 556, 356, 154), self.run.game)
        self.draw_popup(surface)

    def _draw_episode(self, surface, rect):
        game = self.run.game
        started = game.tick > 0
        area = draw_panel(surface, rect, "Episode")
        outcome = OUTCOME_TEXT[game.status] if started else "Not started"
        draw_rows(surface, area, [
            ("Outcome", outcome, OUTCOME_COLORS[game.status]),
            ("Alert level", ALERT_NAMES[game.alert_level], ALERT_COLORS[game.alert_level]),
            ("Episode steps", game.tick),
            ("Loot collected", f"{game.thief.loot_count} item(s)  ${game.thief.loot_value}"),
            ("Energy remaining", f"{game.thief.energy:.0f} / {MAX_ENERGY:.0f}"),
            ("Thief reward  (last / total)",
             f"{self.run.last_reward:.1f} / {game.total_reward:.1f}" if started else DASH),
        ], line_height=20)

    def _draw_thief(self, surface, rect):
        game = self.run.game
        area = draw_panel(surface, rect, "Learning Thief", "Q-learning", COLORS["accent"])
        draw_rows(surface, area, [
            ("Position", str(game.thief.position)),
            ("Next objective (from game)", current_objective(game)),
        ], line_height=20)
        box = pygame.Rect(area.x, area.y + 46, area.width, area.height - 46)
        notes = self.run.controller_notes()
        if self.run.controller is None:
            draw_placeholder(surface, box, detail="Reserved: decisions, Q-values, reward")
        else:
            draw_rows(surface, box, [("Decision", note) for note in notes[:3]], 20)

    def _draw_security(self, surface, rect):
        game = self.run.game
        area = draw_panel(surface, rect, "Learning Security", "Q-learning", COLORS["red"])
        guards = ",  ".join(f"G{i + 1} {g.mode}" for i, g in enumerate(game.security.guards))
        cameras = ",  ".join(f"C{i + 1} {c.direction_names[c.direction_index]}"
                             for i, c in enumerate(game.security.cameras))
        draw_rows(surface, area, [
            ("Guards (scripted)", guards or DASH),
            ("Cameras", cameras or DASH),
        ], line_height=20)
        box = pygame.Rect(area.x, area.y + 46, area.width, area.height - 46)
        describe = getattr(self.security_controller, "describe", None)
        if describe is None:
            draw_placeholder(surface, box, detail="Reserved: current action and reward")
        else:
            draw_rows(surface, box, [("Action", note) for note in describe()[:3]], 20)
