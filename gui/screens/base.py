"""
base.py - What every screen has in common.

A screen is an object with three jobs:

    handle_event(event)   react to the mouse and keyboard
    update(dt)            move time forward (dt = seconds since last frame)
    draw(surface)         paint itself

Buttons go in self.buttons.  When one is chosen, on_action(action) is called.
To change screens, call self.app.show(another_screen).

'music' names the music a screen wants (see gui/audio.py); the App starts it.
"""

import pygame

from gui.audio import audio

# Names of the three modes
MODE_HUMAN_VS_AI = "human_vs_ai"
MODE_AI_VS_AI = "ai_vs_ai"
MODE_RACE = "algorithm_race"

MODE_TITLES = {
    MODE_HUMAN_VS_AI: "Human vs AI",
    MODE_AI_VS_AI: "AI vs AI",
    MODE_RACE: "Algorithm Race",
}

BACK_ACTIONS = ("back", "menu", "quit")


class Screen:
    keyboard_menu = True        # arrows + Enter move between the buttons
    music = "menu"
    mute_key = True             # M mutes the sound on this screen

    def __init__(self, app):
        self.app = app
        self.buttons = []
        self.selected = 0
        self.hover = None           # the button under the mouse, if any
        self.time = 0.0

    # -- input -------------------------------------------------------------
    def handle_event(self, event):
        if event.type == pygame.MOUSEMOTION:
            self.hover = None
            for index, button in enumerate(self.buttons):
                if button.enabled and button.rect.collidepoint(event.pos):
                    self.hover = index
                    self._select(index)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for button in self.buttons:
                if button.enabled and button.rect.collidepoint(event.pos):
                    self.choose(button.action)
                    return
        elif event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                self.on_escape()
            elif self.keyboard_menu:
                self._keyboard(event.key)

    def _keyboard(self, key):
        if key in (pygame.K_UP, pygame.K_LEFT):
            self._select_next(-1)
        elif key in (pygame.K_DOWN, pygame.K_RIGHT, pygame.K_TAB):
            self._select_next(1)
        elif key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            if self.buttons and self.buttons[self.selected].enabled:
                self.choose(self.buttons[self.selected].action)

    def _select(self, index):
        """Highlight a button (with a soft tick when the highlight moves)."""
        if index != self.selected:
            self.selected = index
            audio.play("ui_hover")

    def _select_next(self, direction):
        """Move the highlight, skipping buttons that are switched off."""
        for _ in self.buttons:
            self.selected = (self.selected + direction) % len(self.buttons)
            if self.buttons[self.selected].enabled:
                audio.play("ui_hover")
                return

    def choose(self, action):
        """A button was pressed: play its click, then let the screen react."""
        audio.play("ui_back" if action in BACK_ACTIONS else "ui_click")
        self.on_action(action)

    # -- to be filled in by each screen ----------------------------------
    def on_action(self, action):
        pass

    def on_escape(self):
        pass

    def update(self, dt):
        self.time += dt

    def draw(self, surface):
        pass

    def draw_buttons(self, surface):
        for index, button in enumerate(self.buttons):
            chosen = (self.keyboard_menu and index == self.selected) or index == self.hover
            button.draw(surface, selected=chosen and button.enabled)
