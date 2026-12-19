"""
Tests for walking to a goal chosen by someone else
(walk_to_goal, goal_target and available_goals in algorithms/route_follower.py).

Run from the project folder with:
    python -m unittest discover -s tests -v

This is the hand-over point for Sarah's goal-choosing thief: her Q-table picks
the goal, our path-finder turns it into a tile and walks there.  The tests
play through the real game with Game.step(), using only game.get_state().
"""

import os
import sys
import unittest
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from algorithms import astar, bfs
from algorithms.grid_graph import GridGraph
from algorithms.route_follower import (
    GOALS, GOAL_DOOR, GOAL_ENERGY, GOAL_EXIT, GOAL_KEY, GOAL_LOOT, GOAL_WAIT,
    NEW_OBJECTIVE, RouteFollower, available_goals, goal_target,
)
from environment.game import ACTION_WAIT, Game, STATUS_WON
from environment.vault import Vault

# Sarah's names in ai/thief_goal_agent.py, in her order
SARAHS_GOAL_NAMES = ["KEY", "DOOR", "LOOT", "EXIT", "ENERGY", "WAIT"]

TWO_DOOR_SEED = 5

# A tiny map where the straight-line nearest energy cell is NOT the nearest
# by walking: (3, 1) is 2 tiles away as the crow flies but 10 steps around the
# wall, while (1, 4) is 3 tiles away and 3 steps.
WALL_IN_THE_WAY = [
    "#######",
    "#S#+..#",
    "#.###.#",
    "#.....#",
    "#+....#",
    "###E###",
]


def simple_goal_picker(game):
    """
    A stand-in for Sarah's Q-table: the obvious goal, in mission order.
    (Her agent decides from the state; this one just reads the game.)
    """
    if game.thief.loot_count > 0:
        return "EXIT"
    for goal in ("LOOT", "DOOR", "KEY"):
        if goal_target(game, goal) is not None:
            return goal
    return "WAIT"


def play_with_goals(game, walker, pick_goal, limit=1000):
    while not game.is_over() and game.tick < limit:
        goal = pick_goal(game)
        game.step(walker.walk_to_goal(game.get_state(), goal))
    return game.status


class TestGoalTargets(unittest.TestCase):
    def test_targets_at_the_start_of_the_demo_vault(self):
        game = Game(with_security=False)
        self.assertEqual(goal_target(game, GOAL_KEY), (2, 2))
        self.assertEqual(goal_target(game, GOAL_EXIT), game.vault.exit_pos)
        self.assertIsNone(goal_target(game, GOAL_DOOR))      # no key yet
        self.assertIsNone(goal_target(game, GOAL_LOOT))      # behind the locked door
        self.assertIsNone(goal_target(game, GOAL_WAIT))      # waiting has no tile

    def test_nearest_is_chosen_by_walking_not_by_straight_line(self):
        vault = Vault(layout=WALL_IN_THE_WAY)
        view = SimpleNamespace(vault=vault,
                               thief=SimpleNamespace(position=vault.start, has_key=False))
        self.assertEqual(goal_target(view, GOAL_ENERGY), (1, 4))

    def test_door_goal_needs_the_key(self):
        game = Game(with_security=False)
        self.assertIsNone(goal_target(game, GOAL_DOOR))
        game.thief.has_key = True
        self.assertEqual(goal_target(game, GOAL_DOOR), (22, 6))

    def test_nearest_of_two_locked_doors(self):
        game = Game(with_security=False, seed=TWO_DOOR_SEED)
        doors = game.vault.locked_door_positions()
        self.assertEqual(len(doors), 2)
        game.thief.has_key = True
        target = goal_target(game, GOAL_DOOR)
        self.assertIn(target, doors)
        steps = {}
        for door in doors:
            graph = GridGraph(game.vault, open_doors=(door,))
            steps[door] = bfs.distances_from(graph, game.thief.position).get(door, 10 ** 6)
        self.assertEqual(steps[target], min(steps.values()))

    def test_loot_becomes_possible_once_the_door_is_open(self):
        game = Game(with_security=False)
        self.assertNotIn(GOAL_LOOT, available_goals(game))
        game.vault.unlock_door(*game.vault.locked_door_positions()[0])
        self.assertIn(GOAL_LOOT, available_goals(game))
        self.assertIn(goal_target(game, GOAL_LOOT), game.vault.items)

    def test_available_goals_at_the_start(self):
        goals = available_goals(Game(with_security=False))
        self.assertEqual(goals, [GOAL_KEY, GOAL_EXIT, GOAL_ENERGY, GOAL_WAIT])

    def test_possible_goals_from_a_state_dictionary(self):
        """Controllers only get game.get_state(), so this must work without the game."""
        game = Game(with_security=False)
        walker = RouteFollower(astar)
        self.assertEqual(walker.possible_goals(game.get_state()), available_goals(game))
        game.vault.unlock_door(*game.vault.locked_door_positions()[0])
        self.assertEqual(walker.possible_goals(game.get_state()), available_goals(game))

    def test_sarahs_goal_names_are_understood(self):
        game = Game(with_security=False)
        for name, ours in zip(SARAHS_GOAL_NAMES, GOALS):
            with self.subTest(goal=name):
                self.assertEqual(goal_target(game, name), goal_target(game, ours))

    def test_unknown_goal_is_an_error(self):
        with self.assertRaises(ValueError):
            goal_target(Game(with_security=False), "treasure")


class TestWalkingToGoals(unittest.TestCase):
    def test_a_goal_picker_completes_the_heist(self):
        for algorithm in (astar, bfs):
            with self.subTest(algorithm=algorithm.NAME):
                game = Game(with_security=False)
                status = play_with_goals(game, RouteFollower(algorithm), simple_goal_picker)
                self.assertEqual(status, STATUS_WON)

    def test_same_moves_as_the_mission_thief(self):
        """Picking the mission's own goals must play exactly like choose_action."""
        by_goal, by_mission = Game(with_security=False), Game(with_security=False)
        play_with_goals(by_goal, RouteFollower(astar), simple_goal_picker)
        mission_thief = RouteFollower(astar)
        while not by_mission.is_over() and by_mission.tick < 1000:
            by_mission.step(mission_thief.choose_action(by_mission.get_state()))
        self.assertEqual(by_goal.tick, by_mission.tick)

    def test_wins_on_generated_vaults(self):
        for seed in (1, 3, TWO_DOOR_SEED, 8, 13):
            with self.subTest(seed=seed):
                game = Game(with_security=False, seed=seed)
                self.assertEqual(play_with_goals(game, RouteFollower(astar), simple_goal_picker),
                                 STATUS_WON)

    def test_changing_the_goal_plans_a_new_route(self):
        game = Game(with_security=False)
        walker = RouteFollower(astar)
        for _ in range(3):
            game.step(walker.walk_to_goal(game.get_state(), GOAL_KEY))
        game.step(walker.walk_to_goal(game.get_state(), GOAL_ENERGY))
        self.assertEqual(walker.reasons[-1], NEW_OBJECTIVE)
        self.assertEqual(walker.path[-1], (13, 12))         # now heading for the energy cell
        self.assertEqual(walker.replans, 0)                 # a new goal is not a replan

    def test_wait_and_impossible_goals_stand_still(self):
        game = Game(with_security=False)
        walker = RouteFollower(astar)
        self.assertEqual(walker.walk_to_goal(game.get_state(), "WAIT"), ACTION_WAIT)
        self.assertEqual(walker.stats["status"], "waiting (0 plans, 0 replans)")
        self.assertEqual(walker.walk_to_goal(game.get_state(), "DOOR"), ACTION_WAIT)
        self.assertTrue(walker.stats["status"].startswith("goal not possible now"))
        self.assertEqual(walker.plans, 0)                   # no search was wasted

    def test_describe_shows_the_chosen_goal(self):
        walker = RouteFollower(astar)
        walker.walk_to_goal(Game(with_security=False).get_state(), "ENERGY")
        self.assertIn("Objective: Grab an energy cell", walker.describe())


if __name__ == "__main__":
    unittest.main()
