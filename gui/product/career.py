"""
career.py - The career board and the settings screen.

    CareerScreen     every number on it was counted from real finished jobs
                     (heist/progress.py: record_run, record_clear, record_medals)
    SettingsScreen   volumes, mute, screen shake, fullscreen, reduced effects,
                     and RESET PROGRESS behind a confirmation that has to be typed
"""

import os

import pygame

from gui import fx
from gui.audio import audio
from gui.product import kit
from gui.product.kit import Button, Screen
from gui.theme import WINDOW_WIDTH, WINDOW_HEIGHT
from heist import rating
from heist.challenges import TOTAL_MEDALS
from heist.crew import CREW, CREW_BY_KEY
from heist.levels import LEVELS
from heist.progress import ACHIEVEMENTS

CX = WINDOW_WIDTH // 2
RESET_WORD = "RESET"


def apply_settings(settings, toggle_window=False):
    """Make the saved settings take effect (called at start-up and after every change)."""
    kit.reduced = bool(settings.get("reduced_effects"))
    fx.Shake.enabled = bool(settings.get("screen_shake")) and not kit.reduced
    if toggle_window and os.environ.get("SDL_VIDEODRIVER") != "dummy":
        try:
            pygame.display.toggle_fullscreen()
        except pygame.error:
            pass


class CareerScreen(Screen):
    backdrop = kit.TEAL

    def __init__(self, app):
        super().__init__(app)
        self.buttons = [self.back_button()]

    def on_action(self, action):
        self.app.show_home()

    def draw(self, surface):
        surface.blit(kit.sunburst(kit.TEAL), (0, 0))
        progress = self.app.progress
        stats = progress.stats
        kit.title(surface, "CAREER", 64, (CX, 50))
        share = progress.completion()
        kit.bar(surface, (CX - 260, 96, 520, 16), share, kit.YELLOW)
        kit.text(surface, f"{share * 100:.0f}% of everything there is to earn", 15, kit.CREAM, (CX, 126))

        left = pygame.Rect(40, 150, 330, 480)
        kit.panel(surface, left, kit.CREAM, radius=16)
        favourite = progress.favourite_thief()
        seconds = stats["ticks"] / 8.0
        average = (seconds / stats["runs"]) if stats["runs"] else 0
        rows = [("Jobs cleared", f"{progress.cleared_count()} of {len(LEVELS)}"),
                ("Stars", f"{progress.total_stars()} of {len(LEVELS) * 3}"),
                ("Challenge medals", f"{progress.medal_count()} of {TOTAL_MEDALS}"),
                ("Trophies", f"{len(progress.achievements)} of {len(ACHIEVEMENTS)}"),
                ("Heists attempted", str(stats["runs"])),
                ("Successful escapes", str(stats["escapes"])),
                ("Times caught (lives lost)", str(stats["captures"])),
                ("Jobs lost", str(stats["game_overs"])),
                ("Loot carried out", f"{stats['loot']} pieces"),
                ("Loot value", f"Rs. {stats['loot_value']:,}"),
                ("Gadgets used", str(stats["gadgets"])),
                ("Signature moves", str(stats["moves"])),
                ("Times spotted", str(stats["spotted"])),
                ("Wrong lock codes", str(stats["wrong_codes"])),
                ("Average job time", f"{average:.0f} s" if stats["runs"] else "-"),
                ("Favourite thief", CREW_BY_KEY[favourite].name if favourite else "-")]
        for index, (label, value) in enumerate(rows):
            y = left.y + 26 + index * 28
            kit.text(surface, label, 15, kit.INK, (left.x + 20, y), "midleft")
            kit.text(surface, value, 16, kit.TEAL, (left.right - 20, y), "midright", family="comic")

        middle = pygame.Rect(390, 150, 560, 480)
        kit.panel(surface, middle, kit.CREAM, radius=16)
        kit.text(surface, "JOB", 14, kit.RED, (middle.x + 20, middle.y + 24), "midleft", family="comic")
        kit.text(surface, "STARS", 14, kit.RED, (middle.x + 270, middle.y + 24), family="comic")
        kit.text(surface, "BEST / SHORTEST", 14, kit.RED, (middle.x + 400, middle.y + 24), family="comic")
        kit.text(surface, "MEDALS", 14, kit.RED, (middle.x + 510, middle.y + 24), family="comic")
        for index, level in enumerate(LEVELS):
            y = middle.y + 66 + index * 50
            cleared = progress.is_cleared(level.number)
            colour = kit.INK if cleared else (150, 132, 130)
            kit.text(surface, f"{level.number:02d}  {level.name.upper()}", 20, colour, (middle.x + 20, y), "midleft", family="comic")
            kit.stars(surface, progress.stars(level.number), (middle.x + 270, y), 9, 3)
            best = progress.best_steps(level.number)
            par = rating.par_steps(level)
            kit.text(surface, f"{best} / {par}" if best else f"- / {par}", 16, colour, (middle.x + 400, y))
            if best:
                kit.bar(surface, (middle.x + 350, y + 14, 100, 6), min(1.0, par / float(best)), kit.GREEN)
            for medal in range(3):
                kit.star(surface, (middle.x + 488 + medal * 22, y), 8,
                         kit.YELLOW if medal < progress.medal_count(level.number) else (206, 190, 160))

        right = pygame.Rect(970, 150, 270, 480)
        kit.panel(surface, right, kit.CREAM, radius=16)
        kit.text(surface, "THE CREW", 16, kit.RED, (right.centerx, right.y + 24), family="comic")
        most = max(1, max(runs for runs, _wins in progress.thief_runs.values()))
        for index, thief in enumerate(CREW):
            runs, wins = progress.thief_runs[thief.key]
            y = right.y + 60 + index * 140
            face = kit.picture(f"crew/{thief.key}_walk1", 84)
            surface.blit(face, face.get_rect(center=(right.x + 56, y + 44)))
            kit.text(surface, thief.name.upper(), 22, kit.INK, (right.x + 110, y + 14), "midleft", family="comic")
            kit.text(surface, f"{runs} jobs, {wins} escapes", 14, kit.PLUM, (right.x + 110, y + 40), "midleft")
            kit.bar(surface, (right.x + 110, y + 60, 130, 10), runs / float(most), kit.TEAL)
            if runs:
                kit.text(surface, f"{100 * wins // runs}% success", 13, kit.TEAL, (right.x + 110, y + 84), "midleft")
        kit.text(surface, "Counted from the jobs you actually played. Nothing here is estimated.", 14, kit.CREAM, (CX, 664))
        self.draw_buttons(surface)


SLIDERS = [("Master volume", "master_volume"), ("Music", "music_volume"), ("Effects", "sfx_volume")]
SWITCHES = [("Mute everything", "muted"), ("Screen shake", "screen_shake"), ("Fullscreen", "fullscreen"),
            ("Fill the screen (bigger, a little softer)", "fill_screen"),
            ("Reduced effects (no flashes, flicker or pulsing)", "reduced_effects")]
NEXT_START = "fill_screen"      # this one is read when the window is opened (gui/window.py)


class SettingsScreen(Screen):
    backdrop = kit.PLUM

    def __init__(self, app, previous=None):
        super().__init__(app)
        self.previous = previous
        self.rows = [pygame.Rect(CX - 330, 146 + index * 54, 660, 44) for index in range(len(SLIDERS) + len(SWITCHES))]
        self.row = 0                # the setting chosen with the keyboard
        self.buttons = [Button("RESET PROGRESS", "ask_reset", (CX - 330, 610, 300, 48), size=24),
                        Button("DONE", "back", (CX + 30, 610, 300, 48), size=24)]
        self.selected = 1
        self.confirming = False     # the reset dialog is open
        self.typed = ""
        self.dialog = [Button("CANCEL", "cancel", (CX - 250, 520, 230, 50), size=26),
                       Button("RESET", "reset", (CX + 20, 520, 230, 50), size=26, enabled=False)]
        self.dialog_choice = 0
        self.message = ""

    # -- changing a setting ---------------------------------------------------
    def _slider_rect(self, row):
        return pygame.Rect(row.x + 280, row.y + 13, 320, 18)

    def change(self, index, amount=None, value=None):
        settings = self.app.settings
        if index < len(SLIDERS):
            key = SLIDERS[index][1]
            new = settings.get(key) + amount if value is None else value
            settings.set(key, max(0.0, min(1.0, round(new, 2))))
            audio.play("ui_hover")
        else:
            key = SWITCHES[index - len(SLIDERS)][1]
            settings.set(key, not settings.get(key))
            apply_settings(settings, toggle_window=(key == "fullscreen"))
            if key == NEXT_START:
                self.message = "Saved. The picture changes the next time you start the game."
            audio.play("ui_toggle")

    def on_action(self, action):
        if action == "back":
            if self.previous is not None and hasattr(self.previous, "phase"):
                self.app.resume(self.previous)
            else:
                self.app.show_home()
        elif action == "ask_reset":
            self.confirming, self.typed, self.dialog_choice = True, "", 0
            self.dialog[1].enabled = False

    # -- input -------------------------------------------------------------------
    def handle_event(self, event):
        if self.confirming:
            self._dialog_event(event)
            return
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for index, row in enumerate(self.rows):
                if row.collidepoint(event.pos):
                    self.row = index
                    if index < len(SLIDERS):
                        bar = self._slider_rect(row)
                        self.change(index, value=(event.pos[0] - bar.x) / float(bar.width))
                    else:
                        self.change(index)
                    return
        if event.type == pygame.KEYDOWN and event.key in (pygame.K_UP, pygame.K_w):
            self.row = (self.row - 1) % len(self.rows)
            audio.play("ui_hover")
        elif event.type == pygame.KEYDOWN and event.key in (pygame.K_DOWN, pygame.K_s):
            self.row = (self.row + 1) % len(self.rows)
            audio.play("ui_hover")
        elif event.type == pygame.KEYDOWN and event.key in (pygame.K_LEFT, pygame.K_a, pygame.K_RIGHT, pygame.K_d):
            step = 0.05 if event.key in (pygame.K_RIGHT, pygame.K_d) else -0.05
            self.change(self.row, amount=step)
        elif event.type == pygame.KEYDOWN and event.key == pygame.K_TAB:
            self.selected = (self.selected + 1) % len(self.buttons)
        else:
            super().handle_event(event)

    def _dialog_event(self, event):
        if event.type == pygame.MOUSEMOTION:
            for index, button in enumerate(self.dialog):
                if button.rect.collidepoint(event.pos):
                    self.dialog_choice = index
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for button in self.dialog:
                if button.enabled and button.rect.collidepoint(event.pos):
                    self._dialog_action(button.action)
        elif event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                self._dialog_action("cancel")
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                button = self.dialog[self.dialog_choice]
                if button.enabled:
                    self._dialog_action(button.action)
            elif event.key in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_TAB):
                self.dialog_choice = 1 - self.dialog_choice
            elif event.key == pygame.K_BACKSPACE:
                self.typed = self.typed[:-1]
            elif event.unicode.isalpha() and len(self.typed) < len(RESET_WORD):
                self.typed += event.unicode.upper()
                audio.play("keytap")
            self.dialog[1].enabled = self.typed == RESET_WORD
            if not self.dialog[1].enabled and self.dialog_choice == 1 and event.key in (pygame.K_RETURN,):
                self.dialog_choice = 0

    def _dialog_action(self, action):
        self.confirming = False
        if action == "reset" and self.typed == RESET_WORD:
            self.app.progress.reset()                   # the save file is rewritten at once
            self.app.settings.set("story_seen", False)  # the comic plays again on the next start
            audio.play("power_down")
            self.message = "Career reset. Welcome back to day one."
        else:
            audio.play("ui_back")
        self.typed = ""

    # -- drawing -------------------------------------------------------------------
    def draw(self, surface):
        surface.blit(kit.sunburst(kit.PLUM), (0, 0))
        kit.title(surface, "SETTINGS", 64, (CX, 60))
        kit.text(surface, "Arrows or mouse. Everything here is saved at once.", 15, kit.CREAM, (CX, 112))
        settings = self.app.settings
        for index, row in enumerate(self.rows):
            chosen = index == self.row
            kit.panel(surface, row, kit.CREAM if chosen else kit.PAPER, radius=12, drop=3, width=4 if chosen else 3)
            if index < len(SLIDERS):
                label, key = SLIDERS[index]
                value = settings.get(key)
                kit.text(surface, label, 20, kit.INK, (row.x + 20, row.centery), "midleft", family="comic")
                kit.bar(surface, self._slider_rect(row), value, kit.TEAL, back=(206, 190, 160))
                kit.text(surface, f"{value * 100:.0f}", 18, kit.INK, (row.right - 16, row.centery), "midright", family="comic")
            else:
                label, key = SWITCHES[index - len(SLIDERS)]
                on = bool(settings.get(key))
                kit.text(surface, label, 20, kit.INK, (row.x + 20, row.centery), "midleft", family="comic")
                pill = pygame.Rect(row.right - 96, row.y + 8, 76, 28)
                pygame.draw.rect(surface, kit.INK, pill.inflate(6, 6), border_radius=17)
                pygame.draw.rect(surface, kit.GREEN if on else (150, 136, 140), pill, border_radius=14)
                pygame.draw.circle(surface, kit.CREAM, (pill.right - 14 if on else pill.x + 14, pill.centery), 11)
                kit.text(surface, "ON" if on else "OFF", 13, kit.INK, (pill.x - 12, pill.centery), "midright", family="comic")
        if self.message:
            kit.text(surface, self.message, 17, kit.MINT, (CX, 590), family="bubble")
        for index, button in enumerate(self.buttons):
            if button.action == "ask_reset":
                pygame.draw.rect(surface, kit.INK, button.rect.move(0, 6), border_radius=12)
                pygame.draw.rect(surface, kit.YELLOW if index == self.selected else kit.RED, button.rect, border_radius=12)
                pygame.draw.rect(surface, kit.INK, button.rect, 3, border_radius=12)
                kit.text(surface, button.label, button.size, kit.INK if index == self.selected else kit.CREAM,
                         button.rect.center, family="comic")
            else:
                button.draw(surface, index == self.selected)
        kit.text(surface, "Reset Progress starts the whole career again. Restarting one job is in the pause menu.",
                 14, kit.CREAM, (CX, 682))
        if self.confirming:
            self._draw_dialog(surface)

    def _draw_dialog(self, surface):
        kit.shade(surface, 200)
        card = pygame.Rect(CX - 380, 110, 760, 490)
        kit.panel(surface, card, kit.CREAM, radius=22)
        kit.title(surface, "RESET PROGRESS?", 60, (CX, card.y + 58), kit.RED)
        kit.text(surface, "This erases your career for good. It cannot be undone.", 20, kit.INK, (CX, card.y + 112),
                 family="bubble")
        lost = "Cleared and unlocked jobs, stars and best scores, challenge medals, trophies, " \
               "unlocked gadgets and your kit, failure counters and every career statistic."
        kit.text(surface, "ERASED", 15, kit.RED, (card.x + 50, card.y + 150), "midleft", family="comic")
        kit.paragraph(surface, lost, 16, kit.INK, (card.x + 50, card.y + 164, card.width - 100, 70), line_gap=6)
        kit.text(surface, "KEPT", 15, kit.TEAL, (card.x + 50, card.y + 236), "midleft", family="comic")
        kit.text(surface, "Volumes, mute, screen shake, the window settings and reduced effects.", 16, kit.INK,
                 (card.x + 50, card.y + 262), "midleft")
        kit.text(surface, f"Type  {RESET_WORD}  to unlock the button:", 18, kit.PLUM, (CX, card.y + 312))
        box = pygame.Rect(CX - 130, card.y + 334, 260, 54)
        kit.panel(surface, box, kit.PLUM_DARK, radius=10, drop=3, width=3)
        cursor = "_" if int(self.time * 2) % 2 and len(self.typed) < len(RESET_WORD) else ""
        kit.text(surface, self.typed + cursor, 34, kit.MINT if self.typed == RESET_WORD else kit.CREAM, box.center,
                 family="comic")
        for index, button in enumerate(self.dialog):
            button.draw(surface, index == self.dialog_choice)
