"""
setup.py - The mission briefing: choose the vault and the security opponent.

In "AI vs AI" there is nothing to choose for security: that mode is always
Learning Thief against Learning Security, so the panel only shows its state.

Everything on the briefing is read from the vault that will really be played:
the preview is the actual map, and the counts are counted from it.
"""

import pygame

from ai.controllers import create_security_controller
from environment.game import Game
from environment.mission import MissionSetup, SECURITY_SCRIPTED, SECURITY_LEARNING, SECURITY_NONE
from environment.seeds import random_seed, split_of_seed
from environment.vault import ITEM_GOLD, ITEM_GEM, ITEM_ENERGY
from gui import fx, hud
from gui.audio import audio
from gui.renderer import Renderer
from gui.screens.base import Screen, MODE_TITLES, MODE_HUMAN_VS_AI, MODE_AI_VS_AI, MODE_RACE
from gui.theme import COLORS, get_font, draw_text
from gui.widgets import (
    Button, AWAITING, draw_background, draw_panel, draw_lines, draw_placeholder, draw_chip,
    draw_corner_marks, draw_key_hint,
)

MAX_SEED_DIGITS = 9
PREVIEW_RECT = pygame.Rect(498, 150, 756, 432)

BRIEFINGS = {
    MODE_HUMAN_VS_AI: "You go in first. Then the AI thief attempts the very same vault.",
    MODE_AI_VS_AI: "The trained thief against the trained Security AI. Nobody touches the keys.",
    MODE_RACE: "BFS, A*, Greedy and the Learning Thief each get their own copy of this vault.",
}
SECURITY_NOTES = {
    SECURITY_LEARNING: "The Security AI directs the guards: alerts, door locks, sending a guard.",
    SECURITY_NONE: "An empty facility: nothing stops the racers.",
    SECURITY_SCRIPTED: "Guards and cameras follow their built-in rules.",
}


def presence(guards, cameras):
    """
    A plain word for how watched a vault is, from its real numbers:
    each guard counts 2, each camera 1.  0 = NONE, up to 5 = LIGHT,
    up to 9 = GUARDED, more = HEAVY.  Returns (word, colour, 0-3).
    """
    score = guards * 2 + cameras
    if score == 0:
        return "NONE", COLORS["muted"], 0
    if score <= 5:
        return "LIGHT", COLORS["green"], 1
    if score <= 9:
        return "GUARDED", COLORS["orange"], 2
    return "HEAVY", COLORS["red"], 3


class SetupScreen(Screen):
    def __init__(self, app, mode, setup=None):
        super().__init__(app)
        self.mode = mode
        # The race starts as a pure race (no guards) so the algorithms can finish and be compared.
        setup = setup or MissionSetup(security=SECURITY_NONE if mode == MODE_RACE else SECURITY_SCRIPTED)
        self.use_seed = setup.seed is not None
        self.seed_text = "101" if setup.seed is None else str(setup.seed)
        # AI vs AI always means learning security; the other modes use the choice.
        self.security = SECURITY_LEARNING if mode == MODE_AI_VS_AI else setup.security
        self.preview_age = 0.0          # seconds since the preview last changed
        self._build_preview()
        self._build_buttons()
        self.selected = len(self.buttons) - 2          # "Start"

    def current_setup(self):
        seed = int(self.seed_text or "0") if self.use_seed else None
        return MissionSetup(seed=seed, security=self.security)

    def _build_preview(self):
        self.error = ""
        self.preview_age = 0.0
        try:
            self.renderer = Renderer(Game(with_security=self.security != SECURITY_NONE,
                                          seed=self.current_setup().seed))
        except Exception as error:                     # e.g. VaultGenerationError
            self.renderer = None
            self.error = str(error)

    def _build_buttons(self):
        self.buttons = [
            Button("Demo vault", "demo", (56, 152, 196, 50), active=not self.use_seed),
            Button("Seeded vault", "seeded", (262, 152, 196, 50), active=self.use_seed),
            Button("Random", "random", (322, 218, 136, 44)),
            Button("-", "seed_down", (56, 218, 44, 44), font_size=20),
            Button("+", "seed_up", (266, 218, 44, 44), font_size=20),
            Button("Start", "start", (40, 548, 430, 54),
                   enabled=self.renderer is not None, font_size=20),
            Button("Back", "back", (40, 610, 430, 42)),
        ]
        if self.mode != MODE_AI_VS_AI:
            # Put the security choice just before "Start" and "Back".
            have_model = create_security_controller(self.current_setup()) is not None
            choices = []
            if self.mode == MODE_RACE:                   # only the race can run without guards
                choices.append(("No security  (pure race)", "none", self.security == SECURITY_NONE, True))
            choices.append(("Scripted security", "scripted", self.security == SECURITY_SCRIPTED, True))
            choices.append(("Learning security" if have_model else "Learning security  (not yet available)",
                            "learning", self.security == SECURITY_LEARNING, have_model))
            self.buttons[-2:-2] = [
                Button(label, action, (56, 358 + index * 44, 402, 38), active=active,
                       enabled=enabled, font_size=15)
                for index, (label, action, active, enabled) in enumerate(choices)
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
                    audio.play("type_tick", 1.0)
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
            audio.play("ui_confirm")
            self.app.start_mode(self.mode, self.current_setup())
        elif action in ("none", "scripted", "learning"):
            self.security = {"none": SECURITY_NONE, "scripted": SECURITY_SCRIPTED,
                             "learning": SECURITY_LEARNING}[action]
            self._refresh()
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
        super().update(dt)
        self.preview_age += dt
        if self.renderer:
            self.renderer.update(dt)

    # -- drawing -------------------------------------------------------------
    def draw(self, surface):
        draw_background(surface)
        title = draw_text(surface, MODE_TITLES[self.mode].upper(), get_font(64, False, "display"),
                          COLORS["text"], (40, 22))
        draw_chip(surface, "MISSION BRIEFING", (title.right + 18, 34), COLORS["gold"])
        draw_text(surface, BRIEFINGS[self.mode], get_font(14), COLORS["muted"],
                  (title.right + 18, 62), max_width=1240 - title.right - 18)

        self._draw_vault_panel(surface)
        self._draw_security(surface)
        self.draw_buttons(surface)
        self._draw_preview(surface)
        x = draw_key_hint(surface, "0-9", "type a seed", (40, 668))
        x = draw_key_hint(surface, "ENTER", "start", (x, 668))
        draw_key_hint(surface, "ESC", "back", (x, 668))

    def _draw_vault_panel(self, surface):
        draw_panel(surface, (40, 112, 430, 196), "Vault", "which building")
        seed_box = pygame.Rect(108, 218, 150, 44)
        pygame.draw.rect(surface, (10, 14, 24), seed_box, border_radius=5)
        pygame.draw.rect(surface, COLORS["accent"] if self.use_seed else COLORS["border"],
                         seed_box, 1, border_radius=5)
        shown = (self.seed_text or "0") if self.use_seed else "demo"
        draw_text(surface, "SEED", get_font(9, True), COLORS["dim"], (seed_box.x + 8, seed_box.y + 4))
        draw_text(surface, shown, get_font(20, True),
                  COLORS["text"] if self.use_seed else COLORS["dim"],
                  (seed_box.centerx, seed_box.centery + 4), "center")
        if self.use_seed and int(self.time * 2) % 2 == 0:         # a typing cursor
            width = get_font(20, True).size(shown)[0]
            pygame.draw.rect(surface, COLORS["accent"],
                             (seed_box.centerx + width // 2 + 3, seed_box.centery - 6, 2, 20))
        draw_text(surface, "Type a number to set the seed.", get_font(12), COLORS["muted"], (56, 270))
        draw_text(surface, "The same seed always builds the same vault.", get_font(12),
                  COLORS["muted"], (56, 286), max_width=402)

    def _draw_security(self, surface):
        draw_panel(surface, (40, 318, 430, 216), "Security opponent", "who guards it",
                   COLORS["red"])
        if self.mode != MODE_AI_VS_AI:
            draw_lines(surface, pygame.Rect(56, 496, 402, 34), [SECURITY_NOTES[self.security]],
                       line_height=17, size=12)
            return
        hud.draw_portrait(surface, (56, 362, 70, 84), "security", self.time)
        if create_security_controller(self.current_setup()) is None:
            draw_placeholder(surface, pygame.Rect(140, 362, 318, 84),
                             "Learning Security: " + AWAITING,
                             "Built-in guard and camera rules apply for now")
        else:
            draw_text(surface, "Learning Security", get_font(20, True), COLORS["text"], (142, 366))
            draw_lines(surface, pygame.Rect(142, 396, 316, 60), [
                "A Q-learning agent. It watches the alert",
                "level and decides when to raise it, lock",
                "a door or send a guard.",
            ], line_height=17, size=12)
        draw_lines(surface, pygame.Rect(56, 470, 402, 40),
                   ["This mode always uses the trained Security AI."], COLORS["dim"], 17, 12)

    def _draw_preview(self, surface):
        setup = self.current_setup()
        draw_panel(surface, (486, 112, 780, 562), "Vault preview", setup.vault_name())
        if self.renderer is None:
            draw_lines(surface, pygame.Rect(506, 160, 740, 60), [self.error], COLORS["red"])
            return
        self.renderer.draw_view(surface, PREVIEW_RECT, show_messages=False)
        draw_corner_marks(surface, PREVIEW_RECT.inflate(8, 8), COLORS["accent"], 14)
        if self.preview_age < 0.5:                              # a scan line when the vault changes
            sweep = fx.ease_out(self.preview_age / 0.5)
            y = PREVIEW_RECT.y + int(PREVIEW_RECT.height * sweep)
            veil = pygame.Surface((PREVIEW_RECT.width, PREVIEW_RECT.bottom - y), pygame.SRCALPHA)
            veil.fill((6, 10, 18, 200))
            surface.blit(veil, (PREVIEW_RECT.x, y))
            pygame.draw.line(surface, COLORS["accent"], (PREVIEW_RECT.x, y), (PREVIEW_RECT.right, y), 2)

        vault = self.renderer.game.vault
        empty = self.security == SECURITY_NONE                 # a pure race has no guards or cameras
        guards = 0 if empty else len(vault.guard_routes)
        cameras = 0 if empty else len(vault.camera_setups)
        loot = sum(1 for kind in vault.items.values() if kind in (ITEM_GOLD, ITEM_GEM))
        cells = sum(1 for kind in vault.items.values() if kind == ITEM_ENERGY)
        word, color, pips = presence(guards, cameras)
        y = PREVIEW_RECT.bottom + 12
        hud.draw_stats(surface, (PREVIEW_RECT.x, y, 470, 38), [
            ("Guards", guards), ("Cameras", cameras), ("Locked", len(vault.locked_doors)),
            ("Loot", loot), ("Energy cells", cells),
        ])
        # how watched the vault is, as three pips
        box = pygame.Rect(PREVIEW_RECT.x + 480, y, 276, 38)
        pygame.draw.rect(surface, (14, 20, 32), box, border_radius=4)
        pygame.draw.rect(surface, (30, 40, 60), box, 1, border_radius=4)
        draw_text(surface, "SECURITY PRESENCE", get_font(10, True), COLORS["muted"],
                  (box.x + 8, box.y + 5))
        draw_text(surface, word, get_font(16, True), color, (box.x + 8, box.y + 17))
        for index in range(3):
            pip = pygame.Rect(box.right - 96 + index * 28, box.y + 12, 22, 14)
            pygame.draw.rect(surface, color if index < pips else (26, 34, 52), pip, border_radius=3)
        style = self.renderer.theme_name.title()
        if vault.seed is not None:
            note = (style + "  |  generated vault  |  learning data group: "
                    + split_of_seed(vault.seed))
        else:
            note = style + "  |  the hand-designed demo map."
        draw_text(surface, note, get_font(12), COLORS["muted"], (PREVIEW_RECT.x, y + 46),
                  max_width=470)
        draw_text(surface, "KEY  >  DOOR  >  LOOT  >  EXIT", get_font(12, True), COLORS["accent"],
                  (PREVIEW_RECT.right, y + 46), "topright")
