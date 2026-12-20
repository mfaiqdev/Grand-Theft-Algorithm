"""
mission_screen.py - Shared parts of the screens that show a running game:
the header with buttons, the pause menu and the bottom row of tool panels.
"""

import pygame

from gui.menu import ButtonMenu
from gui.panels import GlassBrain
from gui.screens.base import Screen, MODE_TITLES
from gui.theme import COLORS, WINDOW_WIDTH, get_font, draw_text
from gui.widgets import Button

STEP_INTERVAL = 0.12          # seconds per game tick (Human vs AI; "Fast" in the AI screens)

# The two screens where the AIs play by themselves can be slowed down to watch.
SPEED_LEVELS = (("Slow", 0.5), ("Normal", 0.3), ("Fast", STEP_INTERVAL))
DEFAULT_SPEED = 1


class ModeScreen(Screen):
    """Base class of the three mode screens."""

    keyboard_menu = False     # the arrow keys are used for playing
    mode = None
    pause_message = "Simulation paused."

    def __init__(self, app, setup):
        super().__init__(app)
        self.setup = setup
        self.popup = None            # the pause or mission-end menu, if open
        self.paused = False
        self.step_timer = 0.0
        self.time = 0.0
        self.glass = GlassBrain()
        self.speed = DEFAULT_SPEED       # index into SPEED_LEVELS (AI screens only)

    # -- speed (AI vs AI and Algorithm Race) -------------------------------
    @property
    def step_interval(self):
        return SPEED_LEVELS[self.speed][1]

    def speed_button(self):
        """The header entry that changes the speed: (label, action, enabled)."""
        return ("Speed: " + SPEED_LEVELS[self.speed][0], "speed", True)

    def change_speed(self, step=1):
        self.speed = (self.speed + step) % len(SPEED_LEVELS)
        self.step_timer = 0.0
        self._make_buttons()

    # -- header ------------------------------------------------------------
    def header_buttons(self, extra=()):
        """Buttons on the right of the header.  'extra' = [(label, action, enabled)]."""
        specs = list(extra) + [("Pause", "pause", True), ("Restart", "restart", True),
                               ("Setup", "setup", True), ("Main Menu", "menu", True)]
        buttons = []
        right = WINDOW_WIDTH - 16
        for label, action, enabled in reversed(specs):
            width = max(84, get_font(14, True).size(label)[0] + 24)
            buttons.append(Button(label, action, (right - width, 12, width, 32),
                                  enabled=enabled, font_size=14))
            right -= width + 8
        return buttons[::-1]

    def draw_header(self, surface, subtitle):
        surface.fill(COLORS["background"])
        pygame.draw.rect(surface, COLORS["panel"], (0, 0, WINDOW_WIDTH, 56))
        pygame.draw.line(surface, COLORS["border"], (0, 55), (WINDOW_WIDTH, 55))
        title = draw_text(surface, MODE_TITLES[self.mode], get_font(22, True),
                          COLORS["text"], (16, 14))
        room = self.buttons[0].rect.x - title.right - 28 if self.buttons else None
        draw_text(surface, self.setup.vault_name() + "  |  " + subtitle, get_font(14),
                  COLORS["accent"], (title.right + 16, 20), max_width=room)

    # -- pause ---------------------------------------------------------------
    def pause(self):
        if self.popup is not None:
            return
        self.paused = True
        self.popup = ButtonMenu(
            "PAUSED",
            [("Resume", "resume"), ("Restart Mission", "restart"), ("How to Play", "help"),
             ("Change Setup", "setup"), ("Main Menu", "menu")],
            subtitle=self.pause_message)

    def resume(self):
        self.paused = False
        self.popup = None

    # -- input ---------------------------------------------------------------
    def handle_event(self, event):
        if event.type == pygame.WINDOWFOCUSLOST:
            self.on_focus_lost()
            return
        if self.popup is not None:
            if (self.paused and event.type == pygame.KEYDOWN
                    and event.key in (pygame.K_ESCAPE, pygame.K_p)):
                self.resume()
                return
            action = self.popup.handle_event(event) if self.popup_ready() else None
            if action:
                self.on_action(action)
            return
        if event.type == pygame.KEYDOWN:
            self.on_key(event.key)
        super().handle_event(event)

    def popup_ready(self):
        return True

    def on_focus_lost(self):
        self.pause()

    def on_key(self, key):
        """Keys shared by every mode."""
        if key == pygame.K_p:
            self.pause()
        elif key == pygame.K_r:
            self.restart()
        elif key == pygame.K_g:
            self.toggle_glass_brain()
        elif key == pygame.K_F1:
            for renderer in self.renderers():
                renderer.show_debug_tiles = not renderer.show_debug_tiles

    def on_escape(self):
        self.pause()

    def on_action(self, action):
        """Actions shared by every mode.  Subclasses add their own."""
        if action == "pause":
            self.pause()
        elif action == "resume":
            self.resume()
        elif action == "restart":
            self.restart()
        elif action == "speed":
            self.change_speed()
        elif action == "setup":
            self.app.show_setup(self.mode, self.setup)
        elif action == "menu":
            self.app.show_main_menu()
        elif action == "help":
            self.app.show_help(self)

    # -- to be filled in by each mode ------------------------------------
    def restart(self):
        raise NotImplementedError

    def renderers(self):
        raise NotImplementedError

    def toggle_glass_brain(self):
        """G switches the GlassBrain on, and off again."""
        if self.glass.step is not None or self.glass.running:
            self.glass.clear()
            self.on_glass_brain_closed()
        else:
            self.start_glass_brain()

    def start_glass_brain(self):
        pass

    def on_glass_brain_closed(self):
        pass

    def draw_popup(self, surface):
        if self.popup is not None and self.popup_ready():
            self.popup.draw(surface)

    def show_search_on(self, renderer):
        """Copy what the GlassBrain has explored onto a map."""
        renderer.explored_tiles = self.glass.expanded
        renderer.frontier_tiles = {row[3] for row in self.glass.frontier_rows()}
        step = self.glass.step
        renderer.path_tiles = step.path if step is not None and step.path else []
