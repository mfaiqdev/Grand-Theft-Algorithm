"""
results.py - The heist report: the Human vs AI comparison.

Only real results appear.  A missing result is shown as "-", never guessed.
The verdict follows one fixed rule, printed on the screen: whoever escaped
wins; if both escaped, the bigger loot wins; if the loot is equal, fewer steps.
"""

import pygame

from environment.game import ALERT_NAMES
from environment.player import MAX_ENERGY
from gui import fx, hud
from gui.audio import audio
from gui.screens.base import Screen
from gui.theme import COLORS, get_font, draw_text, mix_colors
from gui.widgets import (
    Button, DASH, AWAITING, ALERT_COLORS, draw_background, draw_chip, draw_corner_marks,
)

OUTCOME_TEXT = {"playing": "In progress", "won": "Escaped", "caught": "Caught",
                "exhausted": "Out of energy", "timeout": "Timeout"}
OUTCOME_COLORS = {"playing": COLORS["text"], "won": COLORS["green"], "caught": COLORS["red"],
                  "exhausted": COLORS["orange"], "timeout": COLORS["orange"]}
VERDICT_RULE = "Escape first, then loot value, then fewer steps."


def comparison_rows(human, ai):
    """
    [(label, human text, ai text)].  A missing result is shown as "-".
    """
    fields = [
        ("Outcome", lambda r: OUTCOME_TEXT[r["outcome"]]),
        ("Loot value", lambda r: "$" + str(r["loot_value"])),
        ("Steps taken", lambda r: str(r["steps"])),
        ("Energy left", lambda r: str(int(r["energy"]))),
        ("Loot items", lambda r: str(r["loot_count"])),
        ("Game ticks", lambda r: str(r["ticks"])),
        ("Peak alert", lambda r: ALERT_NAMES[r["peak_alert"]]),
        ("Times spotted", lambda r: str(r["times_spotted"])),
        ("Total reward", lambda r: f"{r['reward']:.1f}"),
    ]
    return [(label, read(human) if human else DASH, read(ai) if ai else DASH)
            for label, read in fields]


def verdict(human, ai):
    """
    (headline, explanation, colour, winner) from the two real results.
    winner is "human", "ai" or None.
    """
    if human is None or ai is None:
        return "REPORT INCOMPLETE", AWAITING + ": no AI result yet.", COLORS["orange"], None
    human_out, ai_out = human["outcome"] == "won", ai["outcome"] == "won"
    if human_out and not ai_out:
        return "YOU WIN", "You escaped. The AI thief did not.", COLORS["accent"], "human"
    if ai_out and not human_out:
        return "AI WINS", "The AI thief escaped. You did not.", COLORS["purple"], "ai"
    if not human_out:
        return "NO ESCAPE", "Neither thief got out of the vault.", COLORS["red"], None
    if human["loot_value"] != ai["loot_value"]:
        human_wins = human["loot_value"] > ai["loot_value"]
        text = "Both escaped. " + ("You" if human_wins else "The AI") + " carried more loot."
    elif human["steps"] != ai["steps"]:
        human_wins = human["steps"] < ai["steps"]
        text = "Both escaped with equal loot. " + ("You" if human_wins else "The AI") \
            + " needed fewer steps."
    else:
        return "DRAW", "Both escaped with the same loot in the same steps.", COLORS["gold"], None
    if human_wins:
        return "YOU WIN", text, COLORS["accent"], "human"
    return "AI WINS", text, COLORS["purple"], "ai"


class ResultsScreen(Screen):
    def __init__(self, app, mission_screen):
        super().__init__(app)
        self.setup = mission_screen.setup
        self.mode = mission_screen.mode
        self.human = mission_screen.human_result
        self.ai = mission_screen.ai_result
        self.buttons = [
            Button("Replay Same Vault", "replay", (260, 644, 240, 48)),
            Button("Change Setup", "setup", (520, 644, 240, 48)),
            Button("Main Menu", "menu", (780, 644, 240, 48)),
        ]
        self.verdict = verdict(self.human, self.ai)

    def on_enter(self):
        audio.play("notify")

    def on_action(self, action):
        if action == "replay":
            self.app.start_mode(self.mode, self.setup)
        elif action == "setup":
            self.app.show_setup(self.mode, self.setup)
        else:
            self.app.show_main_menu()

    def on_escape(self):
        self.app.show_main_menu()

    # -- drawing -------------------------------------------------------------
    def draw(self, surface):
        draw_background(surface)
        headline, explanation, color, winner = self.verdict
        fx.blit_vignette(surface, (0, 0), surface.get_size(), color, 40)
        title = draw_text(surface, "HEIST REPORT", get_font(64, False, "display"), COLORS["text"],
                          (40, 18))
        security = "no" if self.setup.security == "none" else self.setup.security
        chip = draw_chip(surface, self.setup.vault_name().upper(), (title.right + 18, 30),
                         COLORS["accent"])
        draw_chip(surface, (security + " security").upper(), (chip.right + 8, 30), COLORS["red"])
        draw_text(surface, "Identical starting conditions for both thieves.", get_font(14),
                  COLORS["muted"], (title.right + 18, 60))

        slide = int((1 - fx.ease_out(self.time / 0.5)) * 40)
        self._draw_card(surface, pygame.Rect(40 - slide, 110, 430, 512), "HUMAN PLAYER", self.human,
                        COLORS["accent"], winner == "human")
        self._draw_card(surface, pygame.Rect(810 + slide, 110, 430, 512), "AI THIEF", self.ai,
                        COLORS["purple"], winner == "ai")
        self._draw_verdict(surface, pygame.Rect(486, 110, 308, 512), headline, explanation, color)
        self.draw_buttons(surface)

    def _draw_card(self, surface, rect, name, result, color, winner):
        fx.draw_shadow(surface, rect, 8, 20, 150)
        body = pygame.Surface(rect.size, pygame.SRCALPHA)
        body.blit(fx.vertical_gradient(rect.size, (18, 25, 41, 242), (9, 13, 23, 242)), (0, 0))
        surface.blit(body, rect.topleft)
        pygame.draw.rect(surface, color if winner else mix_colors(COLORS["border"], color, 0.4),
                         rect, 2 if winner else 1)
        pygame.draw.rect(surface, color, (rect.x, rect.y, rect.width, 4))
        if winner:
            draw_corner_marks(surface, rect.inflate(12, 12), color, 16)
            draw_chip(surface, "WINNER", (rect.right - 16, rect.y + 18), COLORS["gold"], "topright")
        carrying = bool(result and result["loot_count"])
        hud.draw_portrait(surface, (rect.x + 20, rect.y + 22, 72, 92), "thief", self.time, color,
                          carrying=carrying)
        draw_text(surface, name, get_font(14, True), color, (rect.x + 108, rect.y + 24))
        if result is None:
            draw_text(surface, "NO RESULT", get_font(46, False, "display"), COLORS["dim"],
                      (rect.x + 106, rect.y + 44))
            draw_text(surface, AWAITING, get_font(14, True), COLORS["orange"],
                      (rect.x + 108, rect.y + 94))
            return
        outcome = result["outcome"]
        draw_text(surface, OUTCOME_TEXT[outcome].upper(), get_font(56, False, "display"),
                  OUTCOME_COLORS[outcome], (rect.x + 106, rect.y + 42), max_width=rect.width - 126)
        # the three headline numbers
        hud.draw_stats(surface, (rect.x + 20, rect.y + 132, rect.width - 40, 46), [
            ("Loot value", "$" + str(result["loot_value"]), COLORS["gold"]),
            ("Steps", result["steps"]),
            ("Energy left", int(result["energy"])),
        ])
        rows = [
            ("Loot items", str(result["loot_count"]), COLORS["text"]),
            ("Game ticks", str(result["ticks"]), COLORS["text"]),
            ("Peak alert", ALERT_NAMES[result["peak_alert"]], ALERT_COLORS[result["peak_alert"]]),
            ("Times spotted", str(result["times_spotted"]),
             COLORS["red"] if result["times_spotted"] else COLORS["green"]),
            ("Total reward", f"{result['reward']:.1f}", COLORS["text"]),
        ]
        for index, (label, value, value_color) in enumerate(rows):
            y = rect.y + 200 + index * 42
            pygame.draw.line(surface, (30, 40, 60), (rect.x + 20, y + 34), (rect.right - 20, y + 34))
            draw_text(surface, label.upper(), get_font(12, True), COLORS["muted"],
                      (rect.x + 22, y + 8))
            draw_text(surface, value, get_font(20, True), value_color, (rect.right - 22, y + 2),
                      "topright")
        # a bar for the energy that was left
        hud.draw_energy(surface, (rect.x + 22, rect.bottom - 86, rect.width - 44, 18),
                        int(result["energy"]), MAX_ENERGY)
        draw_text(surface, "Seed " + (str(result["seed"]) if result["seed"] is not None else "demo"),
                  get_font(11), COLORS["dim"], (rect.x + 22, rect.bottom - 28))

    def _draw_verdict(self, surface, rect, headline, explanation, color):
        pulse = 0.5 + 0.5 * fx.pulse(self.time, 2.0)
        fx.blit_glow(surface, (rect.centerx, rect.y + 150), 190, color, int(40 + 30 * pulse))
        draw_text(surface, "VERDICT", get_font(13, True), COLORS["muted"],
                  (rect.centerx, rect.y + 54), "center")
        appear = fx.ease_out_back(min(1.0, self.time / 0.6))
        font = get_font(int(84 * max(0.3, appear)), False, "display")
        draw_text(surface, headline, font, color, (rect.centerx, rect.y + 124), "center",
                  max_width=rect.width + 20)
        pygame.draw.rect(surface, color, (rect.centerx - 30, rect.y + 180, 60, 3))
        words = explanation.split(" ")
        lines, line = [], ""
        for word in words:                                       # wrap the explanation
            trial = (line + " " + word).strip()
            if get_font(15).size(trial)[0] > rect.width - 30 and line:
                lines.append(line)
                line = word
            else:
                line = trial
        lines.append(line)
        for index, text in enumerate(lines):
            draw_text(surface, text, get_font(15), COLORS["text"],
                      (rect.centerx, rect.y + 206 + index * 22), "center")
        # the rows where the two differ, side by side
        y = rect.y + 300
        draw_text(surface, "YOU", get_font(12, True), COLORS["accent"], (rect.x + 60, y), "center")
        draw_text(surface, "AI", get_font(12, True), COLORS["purple"], (rect.right - 60, y), "center")
        for index, (label, human, ai) in enumerate(comparison_rows(self.human, self.ai)[:4]):
            row_y = y + 26 + index * 34
            draw_text(surface, label.upper(), get_font(10, True), COLORS["dim"],
                      (rect.centerx, row_y + 4), "center")
            draw_text(surface, human, get_font(15, True), COLORS["text"], (rect.x + 60, row_y), "midtop",
                      max_width=110)
            draw_text(surface, ai, get_font(15, True), COLORS["text"], (rect.right - 60, row_y),
                      "midtop", max_width=110)
        draw_text(surface, VERDICT_RULE, get_font(11), COLORS["dim"],
                  (rect.centerx, rect.bottom - 26), "center", max_width=rect.width)
