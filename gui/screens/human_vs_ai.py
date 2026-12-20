"""
human_vs_ai.py - Mode 1.

    Phase "human"   you play the mission
    Phase "ai"      the SAME vault is rebuilt and the AI thief plays it
    then            the results screen compares the two

The AI thief comes from ai/controllers.py.  While none is connected, the AI
phase shows "Awaiting AI Integration" and no result is invented for it.
"""

import pygame

from ai.controllers import create_thief_controller, create_security_controller
from environment.game import (
    ACTION_WAIT, ACTION_UP, ACTION_DOWN, ACTION_LEFT, ACTION_RIGHT,
    ALERT_NAMES, STATUS_PLAYING,
)
from environment.mission import current_objective, objective_progress, SECURITY_LEARNING
from environment.player import MAX_ENERGY
from environment.session import MissionRun
from gui.menu import ButtonMenu
from gui.panels import draw_sentinel, draw_trap_detector
from gui.renderer import Renderer
from gui.screens.base import MODE_HUMAN_VS_AI
from gui.screens.mission_screen import ModeScreen, STEP_INTERVAL
from gui.screens.results import OUTCOME_TEXT, OUTCOME_COLORS, comparison_rows
from gui.theme import COLORS, get_font, draw_text
from gui.widgets import (
    DASH, AWAITING, ALERT_COLORS, draw_panel, draw_rows, draw_bar,
    draw_placeholder, draw_alert_meter, energy_color,
)

MAP_RECT = pygame.Rect(16, 64, 840, 480)
END_SCREEN_DELAY = 0.9        # seconds to look at the final moment before the menu

PHASE_HUMAN = "human"
PHASE_AI = "ai"

# Which keys move the thief
MOVE_KEYS = {
    pygame.K_w: ACTION_UP, pygame.K_UP: ACTION_UP,
    pygame.K_s: ACTION_DOWN, pygame.K_DOWN: ACTION_DOWN,
    pygame.K_a: ACTION_LEFT, pygame.K_LEFT: ACTION_LEFT,
    pygame.K_d: ACTION_RIGHT, pygame.K_RIGHT: ACTION_RIGHT,
}


class HumanVsAIScreen(ModeScreen):
    mode = MODE_HUMAN_VS_AI
    pause_message = "The facility waits for you."

    def __init__(self, app, setup):
        super().__init__(app, setup)
        self.new_comparison()

    # ------------------------------------------------------------------
    # Phases
    # ------------------------------------------------------------------
    def new_comparison(self):
        """Start from the beginning with the human's turn."""
        self.human_result = None
        self.ai_result = None
        self._start_phase(PHASE_HUMAN)

    def restart(self):
        """Replay the current turn.  Restarting the AI turn keeps your result."""
        if self.phase == PHASE_AI:
            self.ai_result = None
            self._start_phase(PHASE_AI)
        else:
            self.new_comparison()

    def start_ai_turn(self):
        self._start_phase(PHASE_AI)

    def _start_phase(self, phase):
        self.phase = phase
        controller = create_thief_controller(self.setup) if phase == PHASE_AI else None
        # Both turns face the same security, so the comparison stays fair.
        security = (create_security_controller(self.setup)
                    if self.setup.security == SECURITY_LEARNING else None)
        self.run = MissionRun(self.setup, controller, security)   # a fresh copy of the vault
        self.renderer = Renderer(self.run.game)
        self.popup = None
        self.paused = False
        self.glass.clear()
        self.held_actions = []          # movement keys currently held (latest last)
        self.queued_action = None       # a quick tap that has not been used yet
        self.step_timer = 0.0
        self.end_timer = 0.0
        self.elapsed = 0.0
        self.waiting_for_input = phase == PHASE_HUMAN
        extra = []
        if phase == PHASE_AI:
            extra = [("View Comparison", "results", self.ai_waiting)]
        self.buttons = self.header_buttons(extra)

    @property
    def ai_waiting(self):
        """True when it is the AI's turn but no AI is connected."""
        return self.phase == PHASE_AI and self.run.controller is None

    def renderers(self):
        return [self.renderer]

    # ------------------------------------------------------------------
    # Input
    # ------------------------------------------------------------------
    def handle_event(self, event):
        if event.type == pygame.KEYUP and event.key in MOVE_KEYS:
            if MOVE_KEYS[event.key] in self.held_actions:
                self.held_actions.remove(MOVE_KEYS[event.key])
            return
        super().handle_event(event)

    def on_key(self, key):
        if self.phase == PHASE_HUMAN and (key in MOVE_KEYS or key == pygame.K_SPACE):
            if key == pygame.K_SPACE:
                self.queued_action = ACTION_WAIT
            else:
                action = MOVE_KEYS[key]
                if action in self.held_actions:
                    self.held_actions.remove(action)
                self.held_actions.append(action)
                self.queued_action = action
            self._react_quickly()
        else:
            super().on_key(key)

    def _react_quickly(self):
        """
        Make a key press feel instant: the first press starts the mission, and
        a press after a long enough pause moves right away.
        """
        if self.waiting_for_input:
            self.waiting_for_input = False
            self.step_timer = STEP_INTERVAL
        elif self.step_timer >= STEP_INTERVAL * 0.5:
            self.step_timer = STEP_INTERVAL

    def pause(self):
        self.held_actions = []
        super().pause()

    def start_glass_brain(self):
        self.glass.start(self.run.game)

    def on_action(self, action):
        if action == "ai_turn":
            self.start_ai_turn()
        elif action == "results":
            self.app.show_results(self)
        else:
            super().on_action(action)

    def on_focus_lost(self):
        if not self.run.over:
            self.pause()

    def popup_ready(self):
        return self.paused or self.end_timer >= END_SCREEN_DELAY

    # ------------------------------------------------------------------
    # Time
    # ------------------------------------------------------------------
    def update(self, dt):
        if self.paused:
            return
        self.time += dt
        self.glass.update(dt)
        self.show_search_on(self.renderer)
        self.renderer.update(dt)
        if self.run.over:
            self.end_timer += dt
            return
        if self.waiting_for_input or self.ai_waiting:
            return                       # nothing moves
        self.elapsed += dt
        self.step_timer += dt
        while self.step_timer >= STEP_INTERVAL and not self.run.over:
            self.step_timer -= STEP_INTERVAL
            if self.phase == PHASE_HUMAN:
                events = self.run.step(self._choose_action())
            else:
                events = self.run.controller_step()
            self.renderer.handle_events(events)
        if self.run.over:
            self._finish_phase()

    def _choose_action(self):
        """A tapped key wins; otherwise use the latest held key; otherwise wait."""
        if self.queued_action is not None:
            action = self.queued_action
            self.queued_action = None
            return action
        if self.held_actions:
            return self.held_actions[-1]
        return ACTION_WAIT

    def _finish_phase(self):
        result = self.run.result()
        if self.phase == PHASE_HUMAN:
            self.human_result = result
            buttons = [("Continue to AI Turn", "ai_turn")]
        else:
            self.ai_result = result
            buttons = [("View Comparison", "results")]
        buttons += [("Restart Mission", "restart"), ("Main Menu", "menu")]
        title, subtitle = {
            "won": ("MISSION COMPLETE", "Escaped with the loot."),
            "caught": ("BUSTED", "Security caught the thief."),
            "exhausted": ("OUT OF ENERGY", "The thief collapsed before escaping."),
            "timeout": ("TIMEOUT", "The step limit was reached."),
        }[result["outcome"]]
        lines = [f"Steps taken:   {result['steps']}",
                 f"Loot value:    ${result['loot_value']}",
                 f"Energy left:   {int(result['energy'])}"]
        self.popup = ButtonMenu(title, buttons, subtitle, lines,
                                OUTCOME_COLORS[result["outcome"]])

    # ------------------------------------------------------------------
    # Drawing
    # ------------------------------------------------------------------
    def draw(self, surface):
        who = "Turn 1 of 2: you" if self.phase == PHASE_HUMAN else "Turn 2 of 2: AI thief"
        clock = f"{int(self.elapsed) // 60}:{int(self.elapsed) % 60:02d}"
        self.draw_header(surface, who + "  |  " + clock)
        self.draw_buttons(surface)
        self.renderer.draw_view(surface, MAP_RECT)
        if self.waiting_for_input:
            self.renderer.draw_banner(surface, MAP_RECT, "MISSION READY",
                                      "Press W A S D or an arrow key to begin")
        elif self.ai_waiting:
            self.renderer.draw_banner(surface, MAP_RECT, AWAITING,
                                      "No AI thief is connected yet. Same vault, fresh start.")
        self._draw_status(surface, (872, 64, 392, 176), "Human player", PHASE_HUMAN,
                          self.human_result)
        self._draw_status(surface, (872, 248, 392, 160), "AI thief", PHASE_AI, self.ai_result)
        self._draw_comparison(surface, (872, 416, 392, 128))
        draw_sentinel(surface, (16, 556, 456, 154), self.run.log.entries)
        self.glass.draw(surface, (480, 556, 420, 154))
        draw_trap_detector(surface, (908, 556, 356, 154), self.run.game)
        self.draw_popup(surface)

    def _draw_status(self, surface, rect, title, phase, result):
        active = self.phase == phase
        tag = "playing now" if active and not self.run.over else ("finished" if result else "")
        area = draw_panel(surface, rect, title, tag)
        if phase == PHASE_AI and self.ai_waiting:
            draw_placeholder(surface, area, detail="Connect an agent in ai/controllers.py")
            return
        if active:
            self._draw_live_status(surface, area)
        elif result:
            draw_rows(surface, area, [
                ("Outcome", OUTCOME_TEXT[result["outcome"]], OUTCOME_COLORS[result["outcome"]]),
                ("Loot", f"{result['loot_count']} item(s)  ${result['loot_value']}"),
                ("Energy left", int(result["energy"])),
                ("Steps taken", result["steps"]),
                ("Peak alert", ALERT_NAMES[result["peak_alert"]]),
            ], line_height=19)
        else:
            draw_placeholder(surface, area, "Waiting for your turn to finish",
                             "The AI plays the same vault afterwards")

    def _draw_live_status(self, surface, area):
        game = self.run.game
        thief = game.thief
        outcome = game.status
        rows = [
            ("Outcome", OUTCOME_TEXT[outcome],
             OUTCOME_COLORS[outcome] if outcome != STATUS_PLAYING else COLORS["text"]),
            ("Loot", f"{thief.loot_count} item(s)  ${thief.loot_value}", COLORS["gold"]),
            ("Steps taken", thief.steps_taken),
            ("Alert level", ALERT_NAMES[game.alert_level], ALERT_COLORS[game.alert_level]),
            ("Objective", current_objective(game)),
        ]
        if self.phase == PHASE_AI:
            notes = self.run.controller_notes()
            rows = rows[:4] + [("Decision", notes[0] if notes else DASH)]
        draw_rows(surface, area, rows, line_height=19)
        draw_alert_meter(surface, area.x + 100, area.y + 3 * 19 + 5, game.alert_level)

        y = area.y + len(rows) * 19 + 6
        draw_text(surface, "Energy", get_font(14), COLORS["muted"], (area.x, y - 3))
        ratio = thief.energy / MAX_ENERGY
        draw_bar(surface, (area.x + 62, y, area.width - 106, 11), ratio, energy_color(ratio))
        draw_text(surface, str(int(thief.energy + 0.999)), get_font(14, True), COLORS["text"],
                  (area.right, y - 3), "topright")
        if self.phase == PHASE_HUMAN:
            for index in range(4):          # progress: key, door, loot, escape
                done = index < objective_progress(game)
                width = (area.width - 24) // 4
                pygame.draw.rect(surface, COLORS["accent"] if done else COLORS["panel_light"],
                                 (area.x + index * (width + 8), y + 22, width, 5),
                                 border_radius=2)

    def _draw_comparison(self, surface, rect):
        area = draw_panel(surface, rect, "Performance comparison")
        draw_text(surface, "You", get_font(13, True), COLORS["accent"], (area.x + 190, area.y))
        draw_text(surface, "AI", get_font(13, True), COLORS["purple"], (area.x + 290, area.y))
        rows = comparison_rows(self.human_result, self.ai_result)
        for index, (label, human, ai) in enumerate(rows[:4]):
            y = area.y + 18 + index * 19
            draw_text(surface, label, get_font(13), COLORS["muted"], (area.x, y))
            draw_text(surface, human, get_font(13, True), COLORS["text"], (area.x + 190, y))
            draw_text(surface, ai, get_font(13, True), COLORS["text"], (area.x + 290, y))
