"""
Tests for route execution and replanning (algorithms/route_follower.py).

Run from the project folder with:
    python -m unittest discover -s tests -v

The classical thief must actually PLAY: it is driven through the real game
with Game.step(), using only game.get_state(), exactly like the screens do.
Security is switched off in most tests, so they check the planning and the
walking, not luck with the guards.
"""

import os
import sys
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ai import controllers
from algorithms import astar, bfs, dfs, greedy
from algorithms.route_follower import (
    RouteFollower, FIRST_PLAN, NEW_OBJECTIVE, MAP_CHANGED, OFF_ROUTE,
)
from environment.game import Game, STATUS_PLAYING, STATUS_WON
from environment.mission import MissionSetup

TWO_DOOR_SEED = 5          # a generated vault with two locked doors


def play(game, follower, limit=1000, before_each_move=None):
    """Let the follower play until the game ends (or 'limit' moves)."""
    while not game.is_over() and game.tick < limit:
        if before_each_move is not None:
            before_each_move(game)
        game.step(follower.choose_action(game.get_state()))
    return game.status


class TestPlayingTheHeist(unittest.TestCase):
    def test_every_algorithm_completes_the_demo_heist(self):
        steps = {}
        for algorithm in (bfs, dfs, greedy, astar):
            with self.subTest(algorithm=algorithm.NAME):
                game = Game(with_security=False)
                self.assertEqual(play(game, RouteFollower(algorithm)), STATUS_WON)
                steps[algorithm.NAME] = game.tick
        self.assertEqual(steps["BFS"], steps["A*"])           # both take shortest routes
        self.assertGreaterEqual(steps["Greedy"], steps["A*"])
        self.assertGreaterEqual(steps["DFS"], steps["A*"])

    def test_plans_once_per_objective_when_nothing_changes(self):
        follower = RouteFollower(astar)
        play(Game(with_security=False), follower)
        self.assertEqual(follower.reasons,
                         [FIRST_PLAN, NEW_OBJECTIVE, NEW_OBJECTIVE, NEW_OBJECTIVE])
        self.assertEqual(follower.replans, 0)

    def test_astar_explores_far_less_than_bfs(self):
        a_star, breadth = RouteFollower(astar), RouteFollower(bfs)
        play(Game(with_security=False), a_star)
        play(Game(with_security=False), breadth)
        self.assertLess(a_star.total_expanded, breadth.total_expanded / 2)

    def test_wins_on_generated_vaults(self):
        for seed in (1, 3, TWO_DOOR_SEED, 8, 13):
            with self.subTest(seed=seed):
                self.assertEqual(play(Game(with_security=False, seed=seed),
                                      RouteFollower(astar)), STATUS_WON)


class TestReplanning(unittest.TestCase):
    @staticmethod
    def push_off_route(game):
        if game.tick == 5:
            game.thief.x, game.thief.y = (6, 12)           # somewhere off the route

    def test_replans_when_pushed_off_its_route(self):
        follower = RouteFollower(astar)
        status = play(Game(with_security=False), follower,
                      before_each_move=self.push_off_route)
        self.assertEqual(status, STATUS_WON)
        self.assertIn(OFF_ROUTE, follower.reasons)
        self.assertEqual(follower.replans, 1)

    def test_without_replanning_it_gets_stuck(self):
        follower = RouteFollower(astar, replan=False)
        status = play(Game(with_security=False), follower, limit=300,
                      before_each_move=self.push_off_route)
        self.assertEqual(status, STATUS_PLAYING)            # never finishes
        self.assertEqual(follower.replans, 0)

    def test_replans_when_another_door_opens(self):
        game = Game(with_security=False, seed=TWO_DOOR_SEED)
        self.assertEqual(len(game.vault.locked_door_positions()), 2)
        follower = RouteFollower(astar)
        first_unlock = []

        def open_the_other_door_later(game):
            locked = game.vault.locked_door_positions()
            if len(locked) == 1 and not first_unlock:
                first_unlock.append(game.tick)
            if first_unlock and game.tick == first_unlock[0] + 3 and locked:
                game.vault.unlock_door(*locked[0])          # opened by someone else

        status = play(game, follower, before_each_move=open_the_other_door_later)
        self.assertEqual(status, STATUS_WON)
        self.assertIn(MAP_CHANGED, follower.reasons)


class TestForTheScreens(unittest.TestCase):
    def test_stats_for_the_race_panel(self):
        game = Game(with_security=False)
        follower = RouteFollower(astar)
        start = game.thief.position
        game.step(follower.choose_action(game.get_state()))
        stats = follower.stats                  # recorded when the move was chosen
        for key in ("states", "time_ms", "status", "path", "path_length", "path_cost"):
            self.assertIn(key, stats)
        self.assertEqual(stats["path"][0], start)                 # the route starts at the thief
        self.assertEqual(stats["path"][1], game.thief.position)   # and it took the first step
        self.assertEqual(stats["status"], "1 plans, 0 replans")

    def test_describe_explains_the_plan(self):
        follower = RouteFollower(greedy)
        follower.choose_action(Game(with_security=False).get_state())
        lines = follower.describe()
        self.assertEqual(lines[0], "Planner: Greedy")
        self.assertIn("Objective: Find the key", lines)

    def test_race_has_three_classical_racers_and_the_learning_thief(self):
        setup = MissionSetup()
        for name, algorithm in ((controllers.RACE_BFS, bfs), (controllers.RACE_ASTAR, astar),
                                (controllers.RACE_GREEDY, greedy)):
            racer = controllers.create_race_controller(name, setup)
            self.assertIsInstance(racer, RouteFollower)
            self.assertIs(racer.algorithm, algorithm)
        # the fourth racer is the trained Q-learning thief (ai/models/thief_goal_q_table.pkl)
        self.assertIsInstance(controllers.create_race_controller(controllers.RACE_LEARNING, setup),
                              controllers.LearnedThiefController)

    def test_classical_thief_with_guards_is_the_baseline(self):
        """With security on, the classical thief ignores guards, so it can be caught."""
        game = Game(seed=None)
        status = play(game, RouteFollower(astar))
        self.assertIn(status, ("won", "caught", "exhausted", "timeout"))
        self.assertNotEqual(status, STATUS_PLAYING)


if __name__ == "__main__":
    unittest.main()
