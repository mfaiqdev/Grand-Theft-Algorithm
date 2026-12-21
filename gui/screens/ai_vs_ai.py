"""
ai_vs_ai.py - Mode 2: Learning Thief vs Learning Security (no human input).

The agents come from ai/controllers.py.  While they are not connected, the
screen shows the real starting state of the vault and reserved panels.  When a
thief controller exists, "Run Episode" lets it play.

Everything on screen is read from the running game and from what the two
controllers report about themselves (their describe() lines).
"""

import pygame

from ai.controllers import create_ai_vs_ai_thief, create_security_controller
from environment.game import ALERT_NAMES, STATUS_PLAYING, STATUS_WON
from environment.mission import current_objective, objective_progress
from environment.player import MAX_ENERGY
from environment.session import MissionRun
from gui import fx, hud
from gui.audio import audio
from gui.panels import draw_sentinel, draw_trap_detector
from gui.product.labview import ComicRenderer as Renderer   # the campaign's board, in the Lab
from gui.screens.base import MODE_AI_VS_AI
from gui.screens.mission_screen import ModeScreen
from gui.screens.results import OUTCOME_TEXT, OUTCOME_COLORS
from gui.theme import COLORS, get_font, draw_text, mix_colors
from gui.widgets import (
    DASH, AWAITING, ALERT_COLORS, draw_panel, draw_rows, draw_placeholder, draw_chip,
    draw_alert_gauge,
)

MAP_RECT = pygame.Rect(16, 66, 840, 480)
COLUMN_X, COLUMN_WIDTH = 872, 392
GUARD_MODE_COLORS = {"patrol": COLORS["orange"], "chase": COLORS["red"],
                     "return": COLORS["muted"]}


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
        self.watcher = hud.GameWatcher(self.run.game, volume=0.9)
        self.popup = None
        self.paused = False
        self.running = False
        self.step_timer = 0.0
        self.security_flash = 0.0       # lights up when the Security AI changes its action
        self.last_security_action = None
        self.end_age = 0.0              # seconds since the episode ended
        self.glass.clear()
        self._make_buttons()
        self.sync_renderers()

    def _make_buttons(self):
        label = "Stop" if self.running else "Run Episode"
        can_run = self.run.controller is not None and not self.run.over
        self.buttons = self.header_buttons([(label, "run", can_run), self.speed_button()])

    def renderers(self):
        return [self.renderer]

    def on_action(self, action):
        if action == "run":
            self.running = not self.running
            if self.running and self.run.game.tick == 0:
                audio.play("mission_start", 0.8)
            self._make_buttons()
        else:
            super().on_action(action)

    def start_glass_brain(self):
        self.glass.start(self.run.game)

    def update(self, dt):
        if self.paused:
            return
        self.time += dt
        self.follow_alert([self.run.game])
        self.security_flash = max(0.0, self.security_flash - dt * 1.4)
        self.glass.update(dt)
        self.show_search_on(self.renderer)
        self.renderer.update(dt)
        if self.run.over:
            self.end_age += dt
        if not self.running:
            return
        self.step_timer += dt
        while self.step_timer >= self.step_interval and not self.run.over:
            self.step_timer -= self.step_interval
            events = self.run.controller_step()
            self.renderer.handle_events(events)
            for door in self.watcher.after_step(events):
                self.renderer.announce("Security AI locked a door", COLORS["red"], door)
            self._watch_security()
        if self.run.over:
            self.running = False
            self._make_buttons()

    def _watch_security(self):
        """Notice when the Security AI picks a different action (for the highlight)."""
        action = getattr(self.security_controller, "last_action", None)
        if action != self.last_security_action:
            self.last_security_action = action
            self.security_flash = 1.0

    def matchup_text(self):
        """The header line.  It says plainly which side is not connected yet."""
        text = "Learning Thief vs Learning Security"
        if self.run.controller is None:
            return text + "  |  " + AWAITING
        if self.security_controller is None:
            return text + "  |  Security: built-in rules for now"
        return text

    # ------------------------------------------------------------------
    # Drawing
    # ------------------------------------------------------------------
    def draw(self, surface):
        connected = self.run.controller is not None
        game = self.run.game
        self.draw_header(surface, self.matchup_text(), game.alert_level)
        self.draw_buttons(surface)
        self.renderer.draw_view(surface, MAP_RECT)
        self.draw_map_frame(surface, MAP_RECT)
        if not connected:
            self.renderer.draw_banner(surface, MAP_RECT, AWAITING,
                                      "Showing the starting state of this vault")
        elif game.tick == 0 and not self.running:
            self.renderer.draw_banner(surface, MAP_RECT, "AGENTS READY",
                                      "Press Run Episode to start the heist")
        elif self.run.over and self.end_age > 0.6:
            self._draw_verdict(surface)
        self._draw_duel(surface, (COLUMN_X, 66, COLUMN_WIDTH, 106))
        self._draw_episode(surface, (COLUMN_X, 180, COLUMN_WIDTH, 186))
        self._draw_thief(surface, (COLUMN_X, 374, COLUMN_WIDTH, 82))
        self._draw_security(surface, (COLUMN_X, 464, COLUMN_WIDTH, 82))
        draw_sentinel(surface, (16, 558, 456, 152), self.run.log.entries)
        self.glass.draw(surface, (480, 558, 420, 152))
        draw_trap_detector(surface, (908, 558, 356, 152), self.run.game)
        self.draw_popup(surface)

    def _draw_verdict(self, surface):
        """Who won, with the real numbers of this episode."""
        result = self.run.result()
        won = result["outcome"] == STATUS_WON
        title = "THIEF ESCAPED" if won else "SECURITY WINS"
        detail = (f"{OUTCOME_TEXT[result['outcome']]} after {result['ticks']} ticks   |   "
                  f"loot ${result['loot_value']}   |   peak alert "
                  f"{ALERT_NAMES[result['peak_alert']]}   |   spotted {result['times_spotted']}x")
        color = COLORS["accent"] if won else COLORS["red"]
        box = pygame.Rect(0, 0, 620, 104)
        box.center = (MAP_RECT.centerx, MAP_RECT.bottom - 90)
        box.y += int((1 - fx.ease_out((self.end_age - 0.6) / 0.35)) * 30)
        fx.draw_shadow(surface, box, 8, 22, 170)
        body = pygame.Surface(box.size, pygame.SRCALPHA)
        body.blit(fx.vertical_gradient(box.size, (18, 26, 42, 244), (8, 12, 22, 244)), (0, 0))
        surface.blit(body, box.topleft)
        pygame.draw.rect(surface, color, box, 1)
        pygame.draw.rect(surface, color, (box.x, box.y, box.width, 3))
        hud.draw_portrait(surface, (box.x + 14, box.y + 16, 62, 72),
                          "thief" if won else "security", self.time, color,
                          carrying=self.run.game.thief.has_loot)
        draw_text(surface, title, get_font(46, False, "display"), color, (box.x + 92, box.y + 12))
        draw_text(surface, detail, get_font(13), COLORS["text"], (box.x + 92, box.y + 62),
                  max_width=box.width - 106)
        draw_text(surface, "Restart to run this vault again", get_font(11, True), COLORS["dim"],
                  (box.x + 92, box.y + 82))

    def _draw_duel(self, surface, rect):
        """The two sides, face to face, with what each is doing right now."""
        rect = pygame.Rect(rect)
        draw_panel(surface, rect)
        game = self.run.game
        middle = rect.centerx
        room = middle - rect.x - 94
        # the thief, on the left
        hud.draw_portrait(surface, (rect.x + 10, rect.y + 10, 50, 86), "thief", self.time,
                          COLORS["accent"], carrying=game.thief.has_loot)
        left = rect.x + 68
        draw_text(surface, "THIEF AI", get_font(12, True), COLORS["accent"], (left, rect.y + 14))
        notes = self.run.controller_notes()
        goal = notes[0] if notes else ("not connected" if self.run.controller is None else DASH)
        draw_text(surface, goal, get_font(15, True), COLORS["text"], (left, rect.y + 34),
                  max_width=room)
        draw_text(surface, "Q-learning + A*" if notes else "waiting", get_font(11),
                  COLORS["muted"], (left, rect.y + 58), max_width=room)
        draw_text(surface, f"energy {game.thief.energy:.0f}", get_font(11), COLORS["muted"],
                  (left, rect.y + 74), max_width=room)
        # the Security AI, on the right
        flash = self.security_flash
        eye_color = mix_colors(COLORS["red"], (255, 255, 255), flash * 0.6)
        hud.draw_portrait(surface, (rect.right - 60, rect.y + 10, 50, 86), "security", self.time,
                          eye_color)
        right = rect.right - 68
        draw_text(surface, "SECURITY AI", get_font(12, True), COLORS["red"], (right, rect.y + 14),
                  "topright")
        describe = getattr(self.security_controller, "describe", None)
        action = describe()[0] if describe else "built-in rules"
        draw_text(surface, action, get_font(15, True),
                  mix_colors(COLORS["text"], COLORS["red"], flash), (right, rect.y + 34),
                  "topright", max_width=room)
        draw_text(surface, "Q-learning" if describe else "scripted guards", get_font(11),
                  COLORS["muted"], (right, rect.y + 58), "topright", max_width=room)
        chasing = sum(1 for guard in game.security.guards if guard.mode == "chase")
        draw_text(surface, f"{chasing} of {len(game.security.guards)} chasing", get_font(11),
                  COLORS["muted"], (right, rect.y + 74), "topright", max_width=room)
        # "VS" in the middle
        pygame.draw.circle(surface, (10, 14, 24), (middle, rect.y + 52), 21)
        pygame.draw.circle(surface, COLORS["border_light"], (middle, rect.y + 52), 21, 1)
        draw_text(surface, "VS", get_font(24, False, "display"), COLORS["gold"],
                  (middle, rect.y + 54), "center")

    def _draw_episode(self, surface, rect):
        game = self.run.game
        started = game.tick > 0
        outcome = OUTCOME_TEXT[game.status] if started else "Not started"
        color = OUTCOME_COLORS[game.status] if game.status != STATUS_PLAYING else COLORS["muted"]
        area = draw_panel(surface, rect, "Episode", outcome, color)
        hud.draw_objective_chain(surface, (area.x, area.y, area.width, 48),
                                 objective_progress(game), self.time)
        hud.draw_energy(surface, (area.x, area.y + 50, area.width, 18), game.thief.energy,
                        MAX_ENERGY)
        reward = f"{self.run.last_reward:.1f} / {game.total_reward:.1f}" if started else DASH
        hud.draw_stats(surface, (area.x, area.y + 74, area.width, 38), [
            ("Steps", game.tick),
            ("Loot", f"${game.thief.loot_value}  ({game.thief.loot_count})", COLORS["gold"]),
            ("Reward  last / total", reward),
        ])
        draw_alert_gauge(surface, (area.x, area.y + 118, area.width, 24), game.alert_level,
                         self.time)

    def _draw_thief(self, surface, rect):
        game = self.run.game
        area = draw_panel(surface, rect, "Learning Thief", "Q-learning", COLORS["accent"])
        notes = self.run.controller_notes()
        if self.run.controller is None:
            draw_placeholder(surface, area, detail="Reserved: decisions, Q-values, reward")
            return
        draw_rows(surface, area, [
            ("Position", str(game.thief.position)),
            ("Decision", "   |   ".join(notes[:3]) if notes else DASH, COLORS["accent"]),
        ], line_height=20)

    def _draw_security(self, surface, rect):
        game = self.run.game
        area = draw_panel(surface, rect, "Learning Security", "Q-learning", COLORS["red"])
        x = area.x
        for index, guard in enumerate(game.security.guards):        # one chip per guard
            x = draw_chip(surface, f"G{index + 1} {guard.mode}", (x, area.y - 2),
                          GUARD_MODE_COLORS.get(guard.mode, COLORS["muted"]), size=11).right + 5
        if not game.security.guards:
            draw_text(surface, "No guards in this vault", get_font(13), COLORS["muted"],
                      (area.x, area.y))
        draw_text(surface, f"{len(game.security.cameras)} cameras", get_font(12), COLORS["muted"],
                  (area.right, area.y + 1), "topright")
        describe = getattr(self.security_controller, "describe", None)
        if describe is None:
            draw_text(surface, "Reserved: current action and reward", get_font(12),
                      COLORS["orange"], (area.x, area.y + 24), max_width=area.width)
        else:
            draw_text(surface, "   |   ".join(describe()[1:3]), get_font(13, True), COLORS["text"],
                      (area.x, area.y + 24), max_width=area.width)
