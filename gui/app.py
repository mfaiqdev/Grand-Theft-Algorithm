"""
app.py - Keeps track of the current screen and switches between screens.

It also owns the things every screen shares: the player's settings, the music
that should be playing, and the short "scanner" wipe between two screens.
"""

import pygame

from gui import fx, hires, window as game_window
from gui.audio import audio
from gui.settings import Settings
from gui.screens.base import MODE_HUMAN_VS_AI, MODE_AI_VS_AI, MODE_RACE
from gui.screens.main_menu import MainMenuScreen
from gui.screens.setup import SetupScreen
from gui.screens.human_vs_ai import HumanVsAIScreen
from gui.screens.ai_vs_ai import AIvsAIScreen
from gui.screens.algorithm_race import AlgorithmRaceScreen
from gui.screens.results import ResultsScreen
from gui.screens.help import HelpScreen
from gui.screens.settings_screen import SettingsScreen
from gui.screens.story import StoryScreen
from gui.theme import WINDOW_WIDTH, WINDOW_HEIGHT, COLORS

FPS = 60
WIPE_TIME = 0.42            # seconds a screen change takes

MODE_SCREENS = {
    MODE_HUMAN_VS_AI: HumanVsAIScreen,
    MODE_AI_VS_AI: AIvsAIScreen,
    MODE_RACE: AlgorithmRaceScreen,
}


class App:
    """Owns the window, the current screen and the game loop."""

    def __init__(self, window, settings=None, present=None):
        self.window = window                # what every screen draws on: 1280 x 720 game pixels
        self.present = present or pygame.display.flip     # puts the finished picture on the screen
        self.running = True
        self.product = False            # True once start_product() switched the campaign on
        self.progress = None            # the campaign save file (heist/progress.py)
        self.settings = settings or Settings()
        fx.Shake.enabled = bool(self.settings.get("screen_shake"))
        self.old_picture = None         # the previous screen, while the wipe runs
        self.wipe = 1.0                 # 0 = wipe just started, 1 = finished
        self.screen = MainMenuScreen(self)
        self._enter(self.screen)

    # -- changing screens --------------------------------------------------
    def show(self, screen):
        """Switch to another screen.  It is the current screen immediately;
        the wipe is only a picture of the old screen sliding away."""
        try:
            self.old_picture = self.window.copy()
            self.wipe = 0.0
        except pygame.error:
            self.old_picture = None
        self.screen = screen
        audio.play("whoosh", 0.7)
        self._enter(screen)

    def _enter(self, screen):
        audio.set_music(getattr(screen, "music", "menu"))
        audio.set_ducked(False)
        if getattr(screen, "music", "menu") != "heist":
            audio.set_tension(0)
        entered = getattr(screen, "on_enter", None)
        if entered:
            entered()

    def show_main_menu(self):
        """The original menu.  In the campaign build it is the "AI & DSA Lab"."""
        if self.product:
            from gui.product.lab import LabScreen
            self.show(LabScreen(self))                  # the planning room, in the campaign's look
        else:
            self.show(MainMenuScreen(self))

    # -- the campaign ("Cache Me If You Can") ----------------------------------
    def start_product(self, progress=None):
        """Switch the campaign on and open its home screen (main.py calls this)."""
        from heist.progress import Progress
        from gui.product.screens import HomeScreen
        from gui.product.career import apply_settings
        self.product = True
        self.progress = progress or Progress()
        apply_settings(self.settings)
        self.screen = HomeScreen(self)
        self._enter(self.screen)

    def show_home(self):
        from gui.product.screens import HomeScreen
        self.show(HomeScreen(self))

    def show_comic(self, then=None):
        from gui.product.screens import ComicScreen
        self.show(ComicScreen(self, then))

    def show_crew(self, then=None):
        from gui.product.screens import CrewScreen
        self.show(CrewScreen(self, then))

    def show_guards(self):
        from gui.product.screens import GuardsScreen
        self.show(GuardsScreen(self))

    def show_jobs(self):
        from gui.product.screens import JobsScreen
        self.show(JobsScreen(self))

    def show_kit(self):
        from gui.product.screens import KitScreen
        self.show(KitScreen(self))

    def show_how(self, previous):
        from gui.product.screens import HowScreen
        self.show(HowScreen(self, previous))

    def show_trophies(self):
        from gui.product.screens import TrophiesScreen
        self.show(TrophiesScreen(self))

    def show_credits(self):
        from gui.product.screens import CreditsScreen
        self.show(CreditsScreen(self))

    def play_job(self, number, coached=False):
        from gui.product.play import PlayScreen
        from heist.levels import LEVELS_BY_NUMBER
        self.show(PlayScreen(self, LEVELS_BY_NUMBER[number], coached))

    def show_daily(self, coached=False):
        from gui.product.play import PlayScreen
        from heist.levels import daily_level
        self.show(PlayScreen(self, daily_level(), coached))

    def resume(self, screen):
        """Go back to a screen that is still alive (a paused job) without restarting it."""
        self.screen = screen
        audio.set_music(getattr(screen, "music", "menu"))

    def exit_game(self):
        self.running = False

    def show_setup(self, mode, setup=None):
        self.show(SetupScreen(self, mode, setup))

    def start_mode(self, mode, setup):
        self.show(MODE_SCREENS[mode](self, setup))

    def show_results(self, mission_screen):
        self.show(ResultsScreen(self, mission_screen))

    def show_help(self, previous):
        self.show(HelpScreen(self, previous))

    def show_settings(self, previous=None):
        if self.product:
            from gui.product.career import SettingsScreen as ProductSettings
            self.show(ProductSettings(self, previous))
        else:
            self.show(SettingsScreen(self, previous or self.screen))

    def show_career(self):
        from gui.product.career import CareerScreen
        self.show(CareerScreen(self))

    def show_compare(self, job=0):
        from gui.product.lab import CompareScreen
        self.show(CompareScreen(self, job))

    def show_story(self):
        self.show(StoryScreen(self))

    def quit(self):
        """'Quit' on the original menu.  In the campaign build that leads back home."""
        if self.product and isinstance(self.screen, MainMenuScreen):
            self.show_home()
        else:
            self.running = False

    # -- settings shared by every screen -----------------------------------------
    def toggle_mute(self):
        self.settings.set("muted", not self.settings.get("muted"))
        audio.play("ui_toggle")

    # -- the loop --------------------------------------------------------------
    def handle_event(self, event):
        if hires.SCALE != 1.0 and hasattr(event, "pos"):
            # The mouse is reported in real pixels; every screen thinks in game pixels.
            event = pygame.event.Event(event.type, dict(event.dict, pos=hires.game_point(event.pos)))
        if event.type == pygame.MOUSEMOTION:
            hires.note_pointer(event.pos)
        if event.type == pygame.QUIT:
            self.running = False
        elif event.type == pygame.KEYDOWN and event.key == pygame.K_F11:
            game_window.toggle_fullscreen()
        elif (event.type == pygame.KEYDOWN and event.key == pygame.K_m
              and getattr(self.screen, "mute_key", True)):
            self.toggle_mute()
        else:
            self.screen.handle_event(event)

    def update(self, dt):
        if self.wipe < 1.0:
            self.wipe = min(1.0, self.wipe + dt / WIPE_TIME)
            if self.wipe >= 1.0:
                self.old_picture = None
        audio.update(dt)
        self.screen.update(dt)

    def draw(self):
        self.screen.draw(self.window)
        if self.old_picture is not None and self.wipe < 1.0:
            self._draw_wipe()

    def _draw_wipe(self):
        """A bright scanner line crosses the window and uncovers the new screen."""
        edge = int(fx.ease_in_out(self.wipe) * (WINDOW_WIDTH + 80)) - 40
        if edge < WINDOW_WIDTH:
            left = max(0, edge)
            self.window.blit(self.old_picture, (left, 0),
                             (left, 0, WINDOW_WIDTH - left, WINDOW_HEIGHT))
        glow = fx.glow(60, COLORS["accent"], 120)
        bar = fx.remember(("wipe_bar",), lambda: pygame.transform.smoothscale(
            glow, (120, WINDOW_HEIGHT + 200)))
        self.window.blit(bar, (edge - 60, -100))
        pygame.draw.line(self.window, (220, 250, 255), (edge, 0), (edge, WINDOW_HEIGHT), 2)

    def run(self):
        clock = pygame.time.Clock()
        while self.running:
            dt = min(clock.tick(FPS) / 1000.0, 0.1)    # cap dt after window drags
            for event in pygame.event.get():
                self.handle_event(event)
            self.update(dt)
            self.draw()
            self.present()
