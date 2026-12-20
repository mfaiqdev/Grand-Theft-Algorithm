"""Tests for connecting the Security AI to the game (controller and session)."""

import os
import tempfile
import unittest
from types import SimpleNamespace

from ai.security_agent import SecurityAgent
from ai.security_controller import SecurityController, load_security_controller
from ai.security_state import get_security_state
from environment.game import (
    Game, ACTION_WAIT, ALERT_CALM, SECURITY_WAIT, SECURITY_RAISE_ALERT,
    SECURITY_LOCK_DOOR, SECURITY_ACTION_NAMES,
)
from environment.session import MissionRun


class FakeSecurity:
    """A controller that always chooses the same action."""

    def __init__(self, action):
        self.action = action
        self.seen_games = []

    def choose_action(self, game):
        self.seen_games.append(game)
        return self.action


class TestSecurityController(unittest.TestCase):
    def setUp(self):
        self.game = Game(seed=5)

    def trained_controller(self, action):
        agent = SecurityAgent(epsilon=0.0)
        state = get_security_state(self.game)
        for _ in range(20):
            agent.learn(state, action, 10.0, state, True)
        return SecurityController(agent)

    def test_it_uses_what_the_agent_learned(self):
        controller = self.trained_controller(SECURITY_LOCK_DOOR)
        self.assertEqual(controller.choose_action(self.game), SECURITY_LOCK_DOOR)

    def test_it_waits_in_a_situation_it_never_met(self):
        controller = SecurityController(SecurityAgent())
        self.assertEqual(controller.choose_action(self.game), SECURITY_WAIT)

    def test_choosing_does_not_change_the_notebook(self):
        controller = SecurityController(SecurityAgent())
        controller.choose_action(self.game)
        self.assertEqual(len(controller.agent.table.q), 0)

    def test_describe_gives_short_lines_for_the_screen(self):
        controller = self.trained_controller(SECURITY_LOCK_DOOR)
        self.assertEqual(len(controller.describe()), 1)       # before any step
        controller.choose_action(self.game)
        lines = controller.describe()
        self.assertLessEqual(len(lines), 3)
        self.assertEqual(lines[0], SECURITY_ACTION_NAMES[SECURITY_LOCK_DOOR])
        self.assertTrue(all(len(line) < 60 for line in lines))


class TestLoading(unittest.TestCase):
    def test_no_saved_model_gives_none(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertIsNone(load_security_controller(
                os.path.join(folder, "missing.pkl")))

    def test_a_saved_notebook_can_be_loaded_and_used(self):
        game = Game(seed=5)
        agent = SecurityAgent(epsilon=0.0)
        state = get_security_state(game)
        for _ in range(20):
            agent.learn(state, SECURITY_RAISE_ALERT, 10.0, state, True)
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "security.pkl")
            agent.save(path)
            controller = load_security_controller(path)
        self.assertEqual(controller.choose_action(game), SECURITY_RAISE_ALERT)

    def test_each_call_gives_a_fresh_controller(self):
        agent = SecurityAgent()
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "security.pkl")
            agent.save(path)
            first = load_security_controller(path)
            second = load_security_controller(path)
        self.assertIsNot(first, second)


class TestShippedModel(unittest.TestCase):
    def test_the_saved_model_loads_and_plays_a_step(self):
        controller = load_security_controller()
        self.assertIsNotNone(controller, "ai/models/security_q.pkl is missing")
        self.assertGreater(len(controller.agent.table.q), 0)
        action = controller.choose_action(Game(seed=5))
        self.assertIn(action, range(len(SECURITY_ACTION_NAMES)))


class TestMissionRunWithSecurity(unittest.TestCase):
    def setUp(self):
        self.setup = SimpleNamespace(seed=5)

    def test_the_security_action_reaches_the_game(self):
        fake = FakeSecurity(SECURITY_RAISE_ALERT)
        run = MissionRun(self.setup, None, fake)
        self.assertEqual(run.game.alert_level, ALERT_CALM)
        run.step(ACTION_WAIT)
        self.assertGreater(run.game.alert_level, ALERT_CALM)
        self.assertIs(fake.seen_games[0], run.game)

    def test_without_a_security_controller_nothing_changes(self):
        run = MissionRun(self.setup)
        run.step(ACTION_WAIT)
        self.assertEqual(run.game.alert_level, ALERT_CALM)


if __name__ == "__main__":
    unittest.main()
