"""
mission_screen.py - Shared parts of the screens that show a running game:
the header with buttons, the pause menu, the sounds of the game and the
bottom row of tool panels.
"""

import pygame

from gui import hud
from gui.audio import audio
from gui.menu import ButtonMenu
from gui.panels import GlassBrain
from gui.screens.base import Screen, MODE_TITLES
from gui.theme import COLORS, WINDOW_WIDTH, get_font, draw_text, mix_colors
from gui.widgets import Button, ALERT_COLORS, draw_chip

STEP_INTERVAL = 0.12          # seconds per game tick (Human vs AI; "Fast" in the AI screens)

# The two screens where the AIs play by themselves can be slowed down to watch.
SPEED_LEVELS = (("Slow", 0.5), ("Normal", 0.3), ("Fast", STEP_INTERVAL))
DEFAULT_SPEED = 1


class ModeScreen(Screen):
    """Base class of the three mode screens."""

    keyboard_menu = False     # the arrow keys are used for playing
    mode = None
    music = "heist"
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
        self.sync_renderers()

    def sync_renderers(self, interval=None):
        """Tell the maps how long a game tick lasts, so walking looks continuous."""
        for renderer in self.renderers():
            renderer.tick_seconds = interval or self.step_interval

    # -- sound ---------------------------------------------------------------
    def follow_alert(self, games):
        """The music grows tense with the highest alert level on screen."""
        if self.app.screen is self:
            running = [game.alert_level for game in games if not game.is_over()]
            audio.set_tension(max(running, default=0))      # a finished mission is quiet again

    # -- header ------------------------------------------------------------
    def header_buttons(self, extra=()):
        """Buttons on the right of the header.  'extra' = [(label, action, enabled)]."""
        specs = list(extra) + [("Pause", "pause", True), ("Restart", "restart", True),
                               ("Setup", "setup", True), ("Main Menu", "menu", True)]
        buttons = []
        right = WINDOW_WIDTH - 16
        for label, action, enabled in reversed(specs):
            width = max(78, get_font(13, True).size(label)[0] + 26)
            buttons.append(Button(label, action, (right - width, 12, width, 32),
                                  enabled=enabled, font_size=13))
            right -= width + 6
        return buttons[::-1]

    def draw_header(self, surface, subtitle, alert_level=0):
        surface.blit(hud.hud_background(), (0, 0))
        pygame.draw.rect(surface, (10, 14, 25), (0, 0, WINDOW_WIDTH, 56))
        line = COLORS["border"] if alert_level == 0 else ALERT_COLORS[alert_level]
        pygame.draw.line(surface, line, (0, 55), (WINDOW_WIDTH, 55))
        pygame.draw.rect(surface, COLORS["accent"], (0, 0, 5, 55))
        title = draw_text(surface, MODE_TITLES[self.mode].upper(), get_font(36, False, "display"),
                          COLORS["text"], (20, 9))
        draw_chip(surface, self.setup.vault_name().upper(), (title.right + 14, 8),
                  COLORS["accent"], size=11)
        room = self.buttons[0].rect.x - title.right - 30 if self.buttons else None
        draw_text(surface, subtitle, get_font(13), COLORS["muted"], (title.right + 15, 33),
                  max_width=room)

    # -- pause ---------------------------------------------------------------
    def pause(self):
        if self.popup is not None:
            return
        self.paused = True
        audio.set_ducked(True)
        self.popup = ButtonMenu(
            "PAUSED",
            [("Resume", "resume"), ("Restart Mission", "restart"), ("How to Play", "help"),
             ("Settings", "settings"), ("Change Setup", "setup"), ("Main Menu", "menu")],
            subtitle=self.pause_message, title_color=COLORS["accent"], stamp="MISSION ON HOLD")

    def resume(self):
        self.paused = False
        self.popup = None
        audio.set_ducked(False)

    def on_enter(self):
        """Called when this screen is shown (again), e.g. back from How to Play."""
        audio.set_ducked(self.paused)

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
            audio.set_ducked(False)
            self.restart()
        elif action == "speed":
            self.change_speed()
        elif action == "setup":
            self.app.show_setup(self.mode, self.setup)
        elif action == "menu":
            self.app.show_main_menu()
        elif action == "help":
            self.app.show_help(self)
        elif action == "settings":
            self.app.show_settings(self)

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
        audio.play("ui_toggle")

    def start_glass_brain(self):
        pass

    def on_glass_brain_closed(self):
        pass

    def draw_popup(self, surface):
        if self.popup is not None and self.popup_ready():
            self.popup.draw(surface)

    def draw_map_frame(self, surface, rect, color=None, label=""):
        """Viewfinder corners around a map, and the name of the vault's style."""
        color = color or mix_colors(COLORS["border"], COLORS["accent"], 0.6)
        if label:
            draw_text(surface, label, get_font(11, True), COLORS["dim"],
                      (pygame.Rect(rect).right - 12, pygame.Rect(rect).y + 10), "topright")
        outer = pygame.Rect(rect).inflate(10, 10)
        length = 16
        for corner, dx, dy in ((outer.topleft, 1, 1), (outer.topright, -1, 1),
                               (outer.bottomleft, 1, -1), (outer.bottomright, -1, -1)):
            x, y = corner[0] - (dx < 0), corner[1] - (dy < 0)
            pygame.draw.lines(surface, color, False,
                              [(x + dx * length, y), (x, y), (x, y + dy * length)], 2)

    def show_search_on(self, renderer):
        """Copy what the GlassBrain has explored onto a map."""
        renderer.explored_tiles = self.glass.expanded
        renderer.frontier_tiles = {row[3] for row in self.glass.frontier_rows()}
        step = self.glass.step
        renderer.path_tiles = step.path if step is not None and step.path else []
