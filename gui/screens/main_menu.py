"""
main_menu.py - The title screen.

Behind the menu the city moves slowly.  On the right, a monitor shows a LIVE
feed: the real trained thief playing against the real trained Security AI on a
generated vault, over and over.  Nothing in the feed is scripted; it is the
same MissionRun the "AI vs AI" mode uses, only smaller.
"""

import math

import pygame

from ai.controllers import create_ai_vs_ai_thief, create_security_controller
from environment.game import Game, ALERT_NAMES
from environment.mission import MissionSetup, SECURITY_LEARNING, current_objective
from environment.session import MissionRun
from gui import fx
from gui.audio import audio
from gui.backdrop import draw_city
from gui.renderer import Renderer
from gui.screens.base import (
    Screen, MODE_HUMAN_VS_AI, MODE_AI_VS_AI, MODE_RACE,
)
from gui.theme import COLORS, WINDOW_WIDTH, WINDOW_HEIGHT, get_font, draw_text, mix_colors
from gui.widgets import Button, ALERT_COLORS, draw_chip, draw_corner_marks, draw_key_hint

DESCRIPTIONS = {
    MODE_HUMAN_VS_AI: [
        "You play the thief, then the AI thief attempts",
        "the same vault under the same starting security.",
        "Ends with a side-by-side comparison.",
    ],
    MODE_AI_VS_AI: [
        "Learning Thief against Learning Security,",
        "with no human input.  Watch two Q-learning",
        "agents try to outplay each other.",
    ],
    MODE_RACE: [
        "BFS, A*, Greedy and the Learning Thief",
        "side by side on four copies of one vault.",
        "See which plan reaches the exit first.",
    ],
    "help": ["Rules, controls and what the map symbols mean."],
    "quit": ["Close the game."],
    "story": ["Watch the comic-book introduction again."],
    "settings": ["Sound volumes, mute and screen shake."],
}
TAGS = {MODE_HUMAN_VS_AI: "MODE 01", MODE_AI_VS_AI: "MODE 02", MODE_RACE: "MODE 03",
        "help": "FIELD MANUAL", "quit": "EXIT", "story": "INTRO", "settings": "OPTIONS"}

FEED_RECT = pygame.Rect(640, 150, 574, 328)
FEED_SEEDS = (17, 38, 59, 78, 19, 37, 58, 97)       # vaults the agents never trained on
FEED_STEP = 0.2                                     # seconds per game tick in the feed
FEED_REST = 3.5                                     # pause on the result before the next vault


class LiveFeed:
    """A small AI vs AI game that keeps playing on the title screen."""

    def __init__(self):
        self.run = None
        self.renderer = None
        self.live = False           # False = only a still picture of the demo vault
        self.index = 0
        self.timer = 0.0
        self.rest = 0.0
        self.delay = 0.6            # start a moment after the menu appears
        self.picture = None         # the last drawn picture of the feed
        self.frame = 0

    def _start(self):
        setup = MissionSetup(FEED_SEEDS[self.index % len(FEED_SEEDS)], SECURITY_LEARNING)
        self.index += 1
        try:
            thief = create_ai_vs_ai_thief(setup)
            if thief is None:
                raise RuntimeError("no trained thief")
            self.run = MissionRun(setup, thief, create_security_controller(setup))
            self.renderer = Renderer(self.run.game)
            self.live = True
        except Exception:                       # no models: show the still demo vault
            self.run = None
            self.renderer = Renderer(Game())
            self.live = False
        self.renderer.tick_seconds = FEED_STEP
        self.timer = 0.0
        self.rest = 0.0

    def update(self, dt):
        if self.renderer is None:
            self.delay -= dt
            if self.delay > 0:
                return
            self._start()
        self.renderer.update(dt)
        if not self.live:
            return
        if self.run.over:
            self.rest += dt
            if self.rest >= FEED_REST:
                self._start()
            return
        self.timer += dt
        while self.timer >= FEED_STEP and not self.run.over:
            self.timer -= FEED_STEP
            self.renderer.handle_events(self.run.controller_step())

    def draw(self, surface, rect, time):
        frame = rect.inflate(16, 56).move(0, -12)
        fx.draw_shadow(surface, frame, 8, 26, 170)
        pygame.draw.rect(surface, (8, 11, 20), frame, border_radius=6)
        pygame.draw.rect(surface, (44, 58, 86), frame, 1, border_radius=6)
        draw_corner_marks(surface, frame.inflate(10, 10), COLORS["accent"], 14)
        # title bar of the monitor
        blink = math.sin(time * 4) > 0
        pygame.draw.circle(surface, COLORS["red"] if blink else (90, 24, 28),
                           (frame.x + 18, frame.y + 16), 5)
        draw_text(surface, "LIVE FEED" if self.live else "VAULT PREVIEW", get_font(13, True),
                  COLORS["text"], (frame.x + 32, frame.y + 8))
        if self.renderer is None:
            pygame.draw.rect(surface, (5, 7, 13), rect)
            draw_text(surface, "CONNECTING...", get_font(14, True), COLORS["dim"], rect.center,
                      "center")
            return
        # Like a real camera feed, the picture is refreshed 30 times a second
        # (every second frame); this halves what the title screen has to draw.
        self.frame += 1
        if self.picture is None or self.frame % 2 == 0:
            if self.picture is None:
                self.picture = pygame.Surface(rect.size)
            whole = self.picture.get_rect()
            self.renderer.draw_view(self.picture, whole, show_messages=False)
            self.picture.blit(fx.scanlines(rect.size, 34, 3), (0, 0))
            self.picture.blit(fx.vignette(rect.size, 110), (0, 0))
        surface.blit(self.picture, rect.topleft)
        if not self.live:
            draw_text(surface, "DEMO VAULT", get_font(12, True), COLORS["muted"],
                      (frame.right - 14, frame.y + 9), "topright")
            return
        game = self.run.game
        draw_text(surface, "LEARNING THIEF  vs  LEARNING SECURITY   |   "
                  + self.run.setup.vault_name().upper(), get_font(12, True), COLORS["muted"],
                  (frame.right - 14, frame.y + 9), "topright")
        # what is really happening in the feed
        y = rect.bottom + 8
        x = rect.x
        x = draw_chip(surface, "ALERT " + ALERT_NAMES[game.alert_level], (x, y),
                      ALERT_COLORS[game.alert_level]).right + 8
        x = draw_chip(surface, "LOOT $" + str(game.thief.loot_value), (x, y),
                      COLORS["gold"]).right + 8
        x = draw_chip(surface, "TICK " + str(game.tick), (x, y), COLORS["muted"]).right + 8
        if game.is_over():
            won = game.status == "won"
            draw_chip(surface, "THIEF ESCAPED" if won else "SECURITY WINS: " + game.status.upper(),
                      (rect.right, y), COLORS["green"] if won else COLORS["red"], "topright")
        else:
            draw_text(surface, current_objective(game), get_font(12, True), COLORS["accent"],
                      (rect.right, y + 4), "topright")


class MenuButton(Button):
    """A wide title-screen entry: number, name and an arrow when chosen."""

    def __init__(self, number, label, action, rect):
        super().__init__(label, action, rect, font_size=20)
        self.number = number

    def draw(self, screen, selected=False, primary=False):
        glow = self._animate(selected)
        rect = self.rect.move(int(10 * glow), 0)
        if glow > 0.02:
            size = (rect.width + 80, rect.height + 50)
            halo = fx.remember(("menu_halo", size), lambda: pygame.transform.smoothscale(
                fx.glow(60, COLORS["accent"], 60), size))
            halo.set_alpha(int(255 * glow))
            screen.blit(halo, (rect.x - 40, rect.y - 25))
        points = fx.chamfer_points(rect, 12)
        pygame.draw.polygon(screen, mix_colors((12, 17, 30), (12, 56, 76), glow), points)
        pygame.draw.polygon(screen, mix_colors((40, 54, 80), COLORS["accent"], glow), points, 1)
        pygame.draw.rect(screen, mix_colors((40, 54, 80), COLORS["accent"], glow),
                         (rect.x + 4, rect.y + 12, 3, rect.height - 24))
        draw_text(screen, self.number, get_font(13, True),
                  mix_colors(COLORS["dim"], COLORS["accent"], glow), (rect.x + 20, rect.centery),
                  "midleft")
        draw_text(screen, self.label.upper(), get_font(21, True),
                  mix_colors((198, 210, 228), (255, 255, 255), glow), (rect.x + 58, rect.centery),
                  "midleft")
        if glow > 0.3:
            cx = rect.right - 26
            pygame.draw.lines(screen, COLORS["accent"], False,
                              [(cx - 5, rect.centery - 7), (cx + 3, rect.centery),
                               (cx - 5, rect.centery + 7)], 3)


class MainMenuScreen(Screen):
    def __init__(self, app):
        super().__init__(app)
        entries = [("Human vs AI", MODE_HUMAN_VS_AI), ("AI vs AI", MODE_AI_VS_AI),
                   ("Algorithm Race", MODE_RACE), ("How to Play", "help"), ("Quit", "quit")]
        self.buttons = [MenuButton(f"{i + 1:02d}", label, action, (84, 322 + i * 54, 380, 44))
                        for i, (label, action) in enumerate(entries)]
        # Smaller entries below the list.  They are kept apart from self.buttons
        # so the five main entries stay exactly as they always were.
        self.extra_buttons = [
            Button("Story", "story", (84, 600, 184, 36), font_size=14, hint="I"),
            Button("Settings", "settings", (280, 600, 184, 36), font_size=14, hint="S"),
        ]
        self.hover_extra = None
        self.feed = LiveFeed()
        self.pointer = None

    # -- input -------------------------------------------------------------
    def handle_event(self, event):
        if event.type == pygame.MOUSEMOTION:
            self.pointer = event.pos
            hover = None
            for index, button in enumerate(self.extra_buttons):
                if button.rect.collidepoint(event.pos):
                    hover = index
            if hover is not None and hover != self.hover_extra:
                audio.play("ui_hover")
            self.hover_extra = hover
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for button in self.extra_buttons:
                if button.rect.collidepoint(event.pos):
                    self.choose(button.action)
                    return
        elif event.type == pygame.KEYDOWN:
            if event.key == pygame.K_i:
                self.choose("story")
                return
            if event.key == pygame.K_s:
                self.choose("settings")
                return
        super().handle_event(event)

    def on_action(self, action):
        if action == "quit":
            self.app.quit()
        elif action == "help":
            self.app.show_help(self)
        elif action == "story":
            self.app.show_story()
        elif action == "settings":
            self.app.show_settings(self)
        else:
            self.app.show_setup(action)

    def update(self, dt):
        super().update(dt)
        self.feed.update(dt)

    # -- drawing -------------------------------------------------------------
    def draw(self, surface):
        draw_city(surface, self.time, self.pointer)
        surface.blit(self._left_shade(), (0, 0))
        self._draw_title(surface)
        self.draw_buttons(surface)
        for index, button in enumerate(self.extra_buttons):
            button.draw(surface, selected=index == self.hover_extra)

        self.feed.draw(surface, FEED_RECT, self.time)
        self._draw_description(surface)

        x = draw_key_hint(surface, "UP/DOWN", "choose", (84, WINDOW_HEIGHT - 60))
        x = draw_key_hint(surface, "ENTER", "confirm", (x, WINDOW_HEIGHT - 60))
        x = draw_key_hint(surface, "F11", "fullscreen", (x, WINDOW_HEIGHT - 60))
        muted = self.app.settings.get("muted")
        draw_key_hint(surface, "M", "sound off" if muted else "mute", (x, WINDOW_HEIGHT - 60))
        draw_text(surface, "DSA + AI Semester Project  |  Group 9", get_font(12),
                  COLORS["dim"], (84, WINDOW_HEIGHT - 32))

    @staticmethod
    def _left_shade():
        """Darkness on the left so the title and the menu are easy to read."""
        def build():
            strip = pygame.Surface((64, 1), pygame.SRCALPHA)
            for x in range(64):
                strip.set_at((x, 0), (4, 6, 14, int(215 * (1 - x / 63) ** 1.3)))
            return pygame.transform.smoothscale(strip, (760, WINDOW_HEIGHT))
        return fx.remember(("menu_shade",), build)

    def _title_picture(self):
        def build():
            picture = pygame.Surface((560, 250), pygame.SRCALPHA)
            font = get_font(112, False, "display")
            top = font.render("GRAND THEFT", True, (236, 242, 252))
            bottom = font.render("ALGORITHM", True, COLORS["accent"])
            light = pygame.Surface(picture.get_size(), pygame.SRCALPHA)
            light.blit(font.render("GRAND THEFT", True, (60, 120, 190)), (20, 14))
            light.blit(font.render("ALGORITHM", True, COLORS["accent"]), (20, 108))
            light = fx.soften(light, 10)
            picture.blit(light, (0, 0))
            picture.blit(light, (0, 0))
            picture.blit(font.render("GRAND THEFT", True, (3, 5, 10)), (23, 18))
            picture.blit(font.render("ALGORITHM", True, (3, 5, 10)), (23, 112))
            picture.blit(top, (20, 14))
            picture.blit(bottom, (20, 108))
            return picture
        return fx.remember(("menu_title",), build)

    def _draw_title(self, surface):
        draw_chip(surface, "A DSA + AI HEIST", (86, 46), COLORS["accent"])
        surface.blit(self._title_picture(), (64, 56))
        # a thin gold rule and the subtitle
        pygame.draw.rect(surface, COLORS["gold"], (86, 284, 44, 3))
        draw_text(surface, "C A C H E   M E   I F   Y O U   C A N", get_font(16, True),
                  COLORS["gold"], (142, 275))

    def _draw_description(self, surface):
        if self.hover_extra is not None:
            button = self.extra_buttons[self.hover_extra]
        else:
            button = self.buttons[self.selected]
        box = pygame.Rect(FEED_RECT.x - 8, 548, FEED_RECT.width + 16, 104)
        body = pygame.Surface(box.size, pygame.SRCALPHA)
        body.blit(fx.vertical_gradient(box.size, (14, 20, 34, 225), (8, 11, 20, 225)), (0, 0))
        surface.blit(body, box.topleft)
        pygame.draw.rect(surface, (40, 54, 80), box, 1)
        pygame.draw.rect(surface, COLORS["accent"], (box.x, box.y, 3, box.height))
        draw_text(surface, TAGS[button.action], get_font(11, True), COLORS["accent"],
                  (box.x + 20, box.y + 12))
        draw_text(surface, button.label.upper(), get_font(30, False, "display"), COLORS["text"],
                  (box.x + 20, box.y + 28))
        for index, line in enumerate(DESCRIPTIONS[button.action]):
            draw_text(surface, line, get_font(14), COLORS["muted"],
                      (box.x + 230, box.y + 18 + index * 24), max_width=box.width - 250)
