"""results.py - The Human vs AI comparison screen.  Only real results appear."""

from environment.game import ALERT_NAMES
from gui.screens.base import Screen
from gui.theme import COLORS, get_font, draw_text
from gui.widgets import Button, DASH, AWAITING, draw_background, draw_panel

OUTCOME_TEXT = {"playing": "In progress", "won": "Escaped", "caught": "Caught",
                "exhausted": "Out of energy", "timeout": "Timeout"}
OUTCOME_COLORS = {"playing": COLORS["text"], "won": COLORS["green"], "caught": COLORS["red"],
                  "exhausted": COLORS["orange"], "timeout": COLORS["orange"]}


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


class ResultsScreen(Screen):
    def __init__(self, app, mission_screen):
        super().__init__(app)
        self.setup = mission_screen.setup
        self.mode = mission_screen.mode
        self.human = mission_screen.human_result
        self.ai = mission_screen.ai_result
        self.buttons = [
            Button("Replay Same Vault", "replay", (260, 626, 240, 48)),
            Button("Change Setup", "setup", (520, 626, 240, 48)),
            Button("Main Menu", "menu", (780, 626, 240, 48)),
        ]

    def on_action(self, action):
        if action == "replay":
            self.app.start_mode(self.mode, self.setup)
        elif action == "setup":
            self.app.show_setup(self.mode, self.setup)
        else:
            self.app.show_main_menu()

    def on_escape(self):
        self.app.show_main_menu()

    def draw(self, surface):
        draw_background(surface)
        draw_text(surface, "Mission comparison", get_font(36, True), COLORS["text"],
                  (640, 52), "center")
        security = "no" if self.setup.security == "none" else self.setup.security
        draw_text(surface, self.setup.vault_name() + "  |  " + security
                  + " security  |  identical starting conditions", get_font(15),
                  COLORS["accent"], (640, 92), "center")
        draw_panel(surface, (260, 126, 760, 476))
        draw_text(surface, "Human player", get_font(18, True), COLORS["accent"],
                  (620, 152), "center")
        draw_text(surface, "AI thief", get_font(18, True), COLORS["purple"],
                  (860, 152), "center")
        for index, (label, human, ai) in enumerate(comparison_rows(self.human, self.ai)):
            y = 200 + index * 38
            draw_text(surface, label, get_font(17), COLORS["muted"], (300, y), "midleft")
            draw_text(surface, human, get_font(17, True), COLORS["text"], (620, y), "center")
            draw_text(surface, ai, get_font(17, True), COLORS["text"], (860, y), "center")
        note = "Both turns are complete." if self.ai else AWAITING + ": no AI result yet."
        draw_text(surface, note, get_font(15, True),
                  COLORS["green"] if self.ai else COLORS["orange"], (640, 568), "center")
        self.draw_buttons(surface)
