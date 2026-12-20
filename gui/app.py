"""
app.py - Keeps track of the current screen and switches between screens.
"""

import pygame

from gui.screens.base import MODE_HUMAN_VS_AI, MODE_AI_VS_AI, MODE_RACE
from gui.screens.main_menu import MainMenuScreen
from gui.screens.setup import SetupScreen
from gui.screens.human_vs_ai import HumanVsAIScreen
from gui.screens.ai_vs_ai import AIvsAIScreen
from gui.screens.algorithm_race import AlgorithmRaceScreen
from gui.screens.results import ResultsScreen
from gui.screens.help import HelpScreen
from gui.theme import WINDOW_WIDTH, WINDOW_HEIGHT

FPS = 60
FADE_SPEED = 4.0            # screen fade-in speed (higher = quicker)

MODE_SCREENS = {
    MODE_HUMAN_VS_AI: HumanVsAIScreen,
    MODE_AI_VS_AI: AIvsAIScreen,
    MODE_RACE: AlgorithmRaceScreen,
}


class App:
    """Owns the window, the current screen and the game loop."""

    def __init__(self, window):
        self.window = window
        self.running = True
        self.fade = 0.0                 # 1.0 = fully black, fades to 0
        self.screen = MainMenuScreen(self)

    # -- changing screens --------------------------------------------------
    def show(self, screen):
        self.screen = screen
        self.fade = 1.0

    def show_main_menu(self):
        self.show(MainMenuScreen(self))

    def show_setup(self, mode, setup=None):
        self.show(SetupScreen(self, mode, setup))

    def start_mode(self, mode, setup):
        self.show(MODE_SCREENS[mode](self, setup))

    def show_results(self, mission_screen):
        self.show(ResultsScreen(self, mission_screen))

    def show_help(self, previous):
        self.show(HelpScreen(self, previous))

    def quit(self):
        self.running = False

    # -- the loop --------------------------------------------------------------
    def handle_event(self, event):
        if event.type == pygame.QUIT:
            self.quit()
        elif event.type == pygame.KEYDOWN and event.key == pygame.K_F11:
            pygame.display.toggle_fullscreen()
        else:
            self.screen.handle_event(event)

    def update(self, dt):
        self.fade = max(0.0, self.fade - dt * FADE_SPEED)
        self.screen.update(dt)

    def draw(self):
        self.screen.draw(self.window)
        if self.fade > 0:               # black overlay after a screen change
            veil = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT))
            veil.set_alpha(int(255 * self.fade * 0.85))
            self.window.blit(veil, (0, 0))

    def run(self):
        clock = pygame.time.Clock()
        while self.running:
            dt = min(clock.tick(FPS) / 1000.0, 0.1)    # cap dt after window drags
            for event in pygame.event.get():
                self.handle_event(event)
            self.update(dt)
            self.draw()
            pygame.display.flip()
