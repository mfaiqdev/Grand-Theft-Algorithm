"""
settings_screen.py - Sound volumes, mute and screen shake.

Every change is used at once and saved to user_settings.json, so it is still
there the next time the game starts.
"""

import pygame

from gui import fx
from gui.audio import audio
from gui.screens.base import Screen
from gui.theme import COLORS, get_font, draw_text
from gui.widgets import Button, Slider, draw_background, draw_panel, draw_key_hint

PANEL = pygame.Rect(290, 150, 700, 400)
ROW_HEIGHT = 56
STEP = 0.05                     # how far an arrow key moves a slider


class SettingsScreen(Screen):
    keyboard_menu = False       # this screen has its own keyboard handling

    def __init__(self, app, previous):
        super().__init__(app)
        self.previous = previous
        self.music = getattr(previous, "music", "menu")     # keep the music that was playing
        settings = app.settings
        top = PANEL.y + 52
        self.sliders = [
            Slider(label, key, (PANEL.x + 24, top + i * ROW_HEIGHT, PANEL.width - 48, 48),
                   settings.get(key))
            for i, (label, key) in enumerate((("Master volume", "master_volume"),
                                              ("Music", "music_volume"),
                                              ("Sound effects", "sfx_volume")))
        ]
        self.toggles = [("Sound", "muted", ("ON", "MUTED"), True),
                        ("Screen shake", "screen_shake", ("OFF", "ON"), False)]
        self.toggle_rects = [pygame.Rect(PANEL.x + 24, top + (3 + i) * ROW_HEIGHT,
                                         PANEL.width - 48, 48) for i in range(len(self.toggles))]
        self.buttons = [Button("Replay Story", "story", (410, 574, 220, 46)),
                        Button("Back", "back", (650, 574, 220, 46))]
        self.focus = 0              # 0-2 sliders, 3-4 switches, 5-6 buttons
        self.rows = len(self.sliders) + len(self.toggles)

    # -- changing things -----------------------------------------------------
    def _set_slider(self, slider, value):
        slider.value = fx.clamp(round(value / STEP) * STEP)
        self.app.settings.set(slider.key, slider.value)

    def _flip(self, index):
        key = self.toggles[index][1]
        self.app.settings.set(key, not self.app.settings.get(key))
        fx.Shake.enabled = bool(self.app.settings.get("screen_shake"))
        audio.play("ui_toggle")

    # -- input -------------------------------------------------------------
    def handle_event(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for index, slider in enumerate(self.sliders):
                if slider.rect.collidepoint(event.pos):
                    self.focus = index
                    slider.dragging = True
                    slider.set_from_x(event.pos[0])
                    self._set_slider(slider, slider.value)
                    return
            for index, rect in enumerate(self.toggle_rects):
                if rect.collidepoint(event.pos):
                    self.focus = len(self.sliders) + index
                    self._flip(index)
                    return
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            for slider in self.sliders:
                if slider.dragging:
                    slider.dragging = False
                    audio.play("ui_toggle")
        elif event.type == pygame.MOUSEMOTION:
            for index, slider in enumerate(self.sliders):
                if slider.dragging:
                    slider.set_from_x(event.pos[0])
                    self._set_slider(slider, slider.value)
                elif slider.rect.collidepoint(event.pos):
                    self.focus = index
            for index, rect in enumerate(self.toggle_rects):
                if rect.collidepoint(event.pos):
                    self.focus = len(self.sliders) + index
            for index, button in enumerate(self.buttons):
                if button.rect.collidepoint(event.pos):
                    self.focus = self.rows + index
        elif event.type == pygame.KEYDOWN:
            self._key(event.key)
            if event.key != pygame.K_ESCAPE:
                return
        super().handle_event(event)

    def _key(self, key):
        total = self.rows + len(self.buttons)
        if key in (pygame.K_UP, pygame.K_w):
            self.focus = (self.focus - 1) % total
            audio.play("ui_hover")
        elif key in (pygame.K_DOWN, pygame.K_s, pygame.K_TAB):
            self.focus = (self.focus + 1) % total
            audio.play("ui_hover")
        elif key in (pygame.K_LEFT, pygame.K_a, pygame.K_RIGHT, pygame.K_d):
            direction = -1 if key in (pygame.K_LEFT, pygame.K_a) else 1
            if self.focus < len(self.sliders):
                slider = self.sliders[self.focus]
                self._set_slider(slider, slider.value + direction * STEP)
                audio.play("ui_toggle")
            elif self.focus < self.rows:
                self._flip(self.focus - len(self.sliders))
        elif key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            if len(self.sliders) <= self.focus < self.rows:
                self._flip(self.focus - len(self.sliders))
            elif self.focus >= self.rows:
                self.choose(self.buttons[self.focus - self.rows].action)

    def on_action(self, action):
        if action == "story":
            self.app.show_story()
        else:
            self.app.show(self.previous)

    def on_escape(self):
        audio.play("ui_back")
        self.app.show(self.previous)

    # -- drawing -------------------------------------------------------------
    def draw(self, surface):
        draw_background(surface)
        draw_text(surface, "SETTINGS", get_font(64, False, "display"), COLORS["text"], (290, 62))
        draw_text(surface, "Changes are saved automatically.", get_font(15), COLORS["muted"],
                  (292, 122))
        draw_panel(surface, PANEL, "Audio and effects")
        for index, slider in enumerate(self.sliders):
            slider.draw(surface, selected=self.focus == index)
        for index, ((label, key, words, inverted), rect) in enumerate(
                zip(self.toggles, self.toggle_rects)):
            self._draw_toggle(surface, rect, label, self.app.settings.get(key), words, inverted,
                              self.focus == len(self.sliders) + index)
        for index, button in enumerate(self.buttons):
            button.draw(surface, selected=self.focus == self.rows + index)
        x = draw_key_hint(surface, "UP/DOWN", "choose", (410, 642))
        x = draw_key_hint(surface, "LEFT/RIGHT", "change", (x, 642))
        draw_key_hint(surface, "M", "mute anywhere", (x, 642))

    @staticmethod
    def _draw_toggle(surface, rect, label, value, words, inverted, selected):
        if selected:
            pygame.draw.rect(surface, (14, 30, 44), rect, border_radius=6)
            pygame.draw.rect(surface, COLORS["accent"], (rect.x, rect.y + 8, 3, rect.height - 16))
        draw_text(surface, label, get_font(18, True),
                  COLORS["text"] if selected else COLORS["muted"],
                  (rect.x + 20, rect.centery), "midleft")
        good = (not value) if inverted else bool(value)
        switch = pygame.Rect(rect.x + 230, rect.centery - 13, 54, 26)
        pygame.draw.rect(surface, (16, 60, 74) if good else (44, 26, 34), switch, border_radius=13)
        pygame.draw.rect(surface, COLORS["accent"] if good else COLORS["red"], switch, 1,
                         border_radius=13)
        knob_x = switch.right - 13 if good else switch.x + 13
        pygame.draw.circle(surface, (235, 245, 255), (knob_x, switch.centery), 9)
        draw_text(surface, words[1] if value else words[0], get_font(15, True),
                  COLORS["accent"] if good else COLORS["red"],
                  (switch.right + 16, rect.centery), "midleft")
