"""
Tests for the Trap Detector panel on the game screens (gui/panels.py).

Run from the project folder with:
    python -m unittest discover -s tests -v

They draw on an invisible surface, so no window opens.
"""

import os
import sys
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame

from environment.game import Game
from environment.vault import ITEM_ENERGY
from gui import theme
from gui.panels import TRAPS, draw_trap_detector

PANEL = (0, 0, 356, 154)


def setUpModule():
    pygame.init()
    pygame.display.set_mode((400, 200))


def tearDownModule():
    theme.clear_font_cache()        # fonts must not be used after quit()
    pygame.quit()


class TestTrapPanel(unittest.TestCase):
    def setUp(self):
        self.surface = pygame.Surface((400, 200))

    def test_without_a_game_it_shows_the_placeholder(self):
        draw_trap_detector(self.surface, PANEL)

    def test_draws_the_report_for_the_demo_vault(self):
        game = Game(with_security=False)
        draw_trap_detector(self.surface, PANEL, game)
        self.assertTrue(TRAPS.report(game.get_state()).winnable)

    def test_draws_the_report_for_a_generated_vault(self):
        draw_trap_detector(self.surface, PANEL, Game(with_security=False, seed=5))

    def test_warns_about_trap_moves(self):
        game = Game(with_security=False)
        game.thief.energy = 26.0
        for tile, kind in list(game.vault.items.items()):
            if kind == ITEM_ENERGY:
                game.vault.take_item(*tile)
        draw_trap_detector(self.surface, PANEL, game)
        report = TRAPS.report(game.get_state())
        self.assertEqual(report.trap_moves, ["DOWN", "LEFT"])


if __name__ == "__main__":
    unittest.main()
