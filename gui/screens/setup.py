"""
setup.py - Choose the vault and the security opponent before a mission.

In "AI vs AI" there is nothing to choose for security: that mode is always
Learning Thief against Learning Security, so the panel only shows its state.
"""

import pygame

from ai.controllers import create_security_controller
from environment.game import Game
from environment.mission import MissionSetup, SECURITY_SCRIPTED, SECURITY_LEARNING
from environment.seeds import random_seed, split_of_seed
from gui.renderer import Renderer
from gui.screens.base import Screen, MODE_TITLES, MODE_AI_VS_AI
from gui.theme import COLORS, get_font, draw_text
from gui.widgets import (
    Button, AWAITING, draw_background, draw_panel, draw_lines, draw_placeholder,
)

MAX_SEED_DIGITS = 9


class SetupScreen(Screen):
    def __init__(self, app, mode, setup=None):
        super().__init__(app)
        self.mode = mode
        setup = setup or MissionSetup()
        self.use_seed = setup.seed is not None
        self.seed_text = "101" if setup.seed is None else str(setup.seed)
        # AI vs AI always means learning security; the other modes use the choice.
        self.security = SECURITY_LEARNING if mode == MODE_AI_VS_AI else setup.security
        self._build_preview()
        self._build_buttons()
        self.selected = len(self.buttons) - 2          # "Start"

    def current_setup(self):
        seed = int(self.seed_text or "0") if self.use_seed else None
        return MissionSetup(seed=seed, security=self.security)

    def _build_preview(self):
        self.error = ""
        try:
            self.renderer = Renderer(Game(seed=self.current_setup().seed))
        except Exception as error:                     # e.g. VaultGenerationError
            self.renderer = None
            self.error = str(error)

    def _build_buttons(self):
        self.buttons = [
            Button("Demo vault", "demo", (48, 150, 130, 44), active=not self.use_seed),
            Button("Seeded vault", "seeded", (188, 150, 150, 44), active=self.use_seed),
            Button("Random", "random", (348, 150, 100, 44)),
            Button("-", "seed_down", (48, 230, 44, 44)),
            Button("+", "seed_up", (240, 230, 44, 44)),
            Button("Start", "start", (48, 580, 400, 52),
                   enabled=self.renderer is not None, font_size=19),
            Button("Back", "back", (48, 642, 400, 44)),
        ]
        if self.mode != MODE_AI_VS_AI:
            # Put the security choice just before "Start" and "Back".
            have_model = create_security_controller(self.current_setup()) is not None
            self.buttons[-2:-2] = [
                Button("Scripted security", "scripted", (48, 360, 400, 44),
                       active=self.security == SECURITY_SCRIPTED),
                Button("Learning security" if have_model
                       else "Learning security  (not yet available)", "learning",
                       (48, 414, 400, 44), active=self.security == SECURITY_LEARNING,
                       enabled=have_model),
            ]

    # -- input -------------------------------------------------------------
    def handle_event(self, event):
        if event.type == pygame.KEYDOWN:
            if event.unicode.isdigit() and event.unicode.isascii():
                # Typing the first digit starts a new number.
                if not self.use_seed:
                    self.seed_text = ""
                if len(self.seed_text) < MAX_SEED_DIGITS:
                    self._set_seed(self.seed_text + event.unicode)
                return
            if event.key == pygame.K_BACKSPACE and self.use_seed:
                self._set_seed(self.seed_text[:-1])
                return
        super().handle_event(event)

    def _set_seed(self, text):
        self.use_seed = True
        self.seed_text = str(int(text)) if text else ""
        self._refresh()

    def _refresh(self):
        self._build_preview()
        self._build_buttons()

    def on_action(self, action):
        if action == "back":
            self.app.show_main_menu()
        elif action == "start":
            self.app.start_mode(self.mode, self.current_setup())
        elif action in ("scripted", "learning"):
            self.security = SECURITY_SCRIPTED if action == "scripted" else SECURITY_LEARNING
            self._build_buttons()
        elif action == "demo":
            self.use_seed = False
            self._refresh()
        elif action == "seeded":
            self.use_seed = True
            self._refresh()
        elif action == "random":
            self._set_seed(str(random_seed()))
        elif action in ("seed_down", "seed_up"):
            change = 1 if action == "seed_up" else -1
            current = int(self.seed_text or "0") if self.use_seed else int(self.seed_text or "0") - change
            self._set_seed(str(max(0, min(10 ** MAX_SEED_DIGITS - 1, current + change))))

    def on_escape(self):
        self.app.show_main_menu()

    def update(self, dt):
        if self.renderer:
            self.renderer.update(dt)

    # -- drawing -------------------------------------------------------------
    def draw(self, surface):
        draw_background(surface)
        draw_text(surface, MODE_TITLES[self.mode], get_font(34, True), COLORS["text"], (32, 24))
        draw_text(surface, "Mission setup", get_font(16), COLORS["accent"], (32, 68))

        draw_panel(surface, (32, 112, 432, 180), "Vault")
        seed_box = pygame.Rect(100, 230, 132, 44)
        pygame.draw.rect(surface, COLORS["panel_light"], seed_box, border_radius=8)
        pygame.draw.rect(surface, COLORS["accent"] if self.use_seed else COLORS["border"],
                         seed_box, 1, border_radius=8)
        shown = (self.seed_text or "0") if self.use_seed else "demo"
        draw_text(surface, shown, get_font(19, True), COLORS["text"], seed_box.center, "center")
        draw_lines(surface, pygame.Rect(300, 236, 150, 40),
                   ["Type a number", "to set the seed"], line_height=17)

        self._draw_security(surface)
        self.draw_buttons(surface)
        self._draw_preview(surface)

    def _draw_security(self, surface):
        draw_panel(surface, (32, 322, 432, 180), "Security opponent")
        if self.mode != MODE_AI_VS_AI:
            text = ("The Security AI directs the guards: alerts, door locks, sending a guard."
                    if self.security == SECURITY_LEARNING
                    else "Guards and cameras follow their built-in rules.")
            draw_lines(surface, pygame.Rect(48, 468, 400, 30), [text])
            return
        if create_security_controller(self.current_setup()) is None:
            draw_placeholder(surface, pygame.Rect(48, 360, 400, 96),
                             "Learning Security: " + AWAITING,
                             "Built-in guard and camera rules apply for now")
        else:
            draw_lines(surface, pygame.Rect(48, 360, 400, 30), ["Learning Security"],
                       COLORS["text"])

    def _draw_preview(self, surface):
        area = draw_panel(surface, (480, 112, 784, 574), "Vault preview",
                          self.current_setup().vault_name())
        if self.renderer is None:
            draw_lines(surface, area, [self.error], COLORS["red"])
            return
        self.renderer.draw_view(surface, (488, 148, 768, 439), show_messages=False)
        vault = self.renderer.game.vault
        lines = [
            f"Guards: {len(vault.guard_routes)}    Cameras: {len(vault.camera_setups)}"
            f"    Locked doors: {len(vault.locked_doors)}    Items: {len(vault.items)}",
            "The same seed always builds exactly this vault.",
        ]
        if vault.seed is not None:
            lines.append("Learning data group for this seed: " + split_of_seed(vault.seed))
        else:
            lines[1] = "The hand-designed demo map."
        draw_lines(surface, pygame.Rect(496, 602, 752, 70), lines, line_height=22, size=15)
