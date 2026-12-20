"""Tests for the mission record, the event log and the route preview."""

import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from algorithms import astar, bfs, greedy
from environment.event_log import EventLog
from environment.game import Game, ACTION_WAIT, STATUS_TIMEOUT
from environment.mission import MissionSetup, current_objective, objective_target
from environment.route_preview import preview_route
from environment.session import MissionRun


class Stander:
    def choose_action(self, state):
        return ACTION_WAIT

    def describe(self):
        return ["standing"]


class TestMissionRun(unittest.TestCase):
    def test_no_events_are_invented(self):
        log = EventLog(Game(with_security=False))
        log.update({"events": []})
        self.assertEqual(log.entries, [])

    def test_real_events_are_logged(self):
        run = MissionRun(MissionSetup())
        run.game.thief.x, run.game.thief.y = 3, 2           # next to the key
        run.step(3)                                          # left
        self.assertIn("Thief collected the key", [m for _t, _k, m in run.log.entries])

    def test_result_reports_the_real_game(self):
        run = MissionRun(MissionSetup(seed=101))
        run.step(ACTION_WAIT)
        result = run.result()
        self.assertEqual((result["seed"], result["ticks"], result["finished"]), (101, 1, False))

    def test_same_setup_gives_identical_starting_conditions(self):
        setup = MissionSetup(seed=202)
        self.assertEqual(MissionRun(setup).game.get_state(), MissionRun(setup).game.get_state())

    @mock.patch("environment.session.MAX_EPISODE_STEPS", 50)   # small limit, same rule
    def test_controller_is_cut_off_at_the_limit(self):
        run = MissionRun(MissionSetup(), Stander())
        run.game.security.guards.clear()
        run.game.security.cameras.clear()
        run.log = EventLog(run.game)
        for _ in range(70):
            run.controller_step()
        self.assertEqual(run.game.status, STATUS_TIMEOUT)
        self.assertEqual(run.game.tick, 50)
        self.assertEqual(run.controller_notes(), ["standing"])

    def test_no_controller_means_nothing_happens(self):
        run = MissionRun(MissionSetup())
        run.controller_step()
        self.assertEqual(run.game.tick, 0)


class TestRoutePreview(unittest.TestCase):
    def test_preview_uses_the_real_search(self):
        for seed in (None, 101, 202):
            game = Game(seed=seed)
            self.assertEqual(current_objective(game), "Find the key")
            target = objective_target(game)
            for module in (bfs, astar, greedy):
                preview = preview_route(game, module)
                self.assertEqual(preview.result.path[-1], target)
                self.assertGreater(preview.result.nodes_expanded, 0)
            self.assertEqual(preview_route(game, astar).result.steps,
                             preview_route(game, bfs).result.steps)
            self.assertEqual(game.tick, 0)


if __name__ == "__main__":
    unittest.main()
