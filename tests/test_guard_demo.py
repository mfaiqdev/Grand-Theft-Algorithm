"""
Tests for tools/guard_pathfinding_demo.py: install() changes the game for the
demo, and uninstall() must put EVERYTHING back.

Run from the project folder with:
    python -m unittest discover -s tests -v

Why this matters: install(scenario=True) also changes a game setting (how
long guards keep chasing).  If a test leaves that setting changed, later
tests in the same run play by different rules.  On Windows this made the ML
test's data differ between the main process and its helper processes.
"""

import os
import sys
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from environment import security
from environment.game import Game
from environment.security import Guard
from gui.renderer import Renderer
from tools import guard_pathfinding_demo as demo


def snapshot():
    return (Guard._chase_step, Renderer._draw_guards, Renderer.draw_view,
            Game.reset, security.GUARD_GIVE_UP_TICKS, demo.SEARCH)


class TestGuardDemoCleansUp(unittest.TestCase):
    def tearDown(self):
        demo.uninstall()                  # never leave the demo installed

    def test_install_changes_the_game(self):
        before = snapshot()
        demo.install(scenario=True, algorithm="astar")
        after = snapshot()
        self.assertIsNot(after[0], before[0])
        self.assertNotEqual(after[4], before[4])          # guards are more patient
        self.assertEqual(after[5].NAME, "A*")

    def test_uninstall_puts_everything_back(self):
        before = snapshot()
        demo.install(scenario=True, algorithm="astar")
        demo.uninstall()
        self.assertEqual(snapshot(), before)

    def test_installing_twice_still_restores_the_originals(self):
        before = snapshot()
        demo.install(scenario=True)
        demo.install(scenario=True, algorithm="dfs")
        demo.uninstall()
        self.assertEqual(snapshot(), before)


if __name__ == "__main__":
    unittest.main()
