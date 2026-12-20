"""Tests for the 5000-step limit and the "timeout" outcome."""

import contextlib
import io
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ai import train_thief
from ai.thief_agent import ThiefAgent
from environment.game import (
    Game, ACTION_WAIT, STATUS_TIMEOUT, STATUS_PLAYING, STATUS_CAUGHT, STATUS_EXHAUSTED,
    MAX_EPISODE_STEPS,
)


class Waiter(ThiefAgent):
    """Always stands still, and remembers the "done" flags it was given."""

    def __init__(self):
        super().__init__()
        self.done_flags = []

    def choose_action(self, state, explore=True):
        return ACTION_WAIT

    def learn(self, state, action, reward, next_state, done):
        self.done_flags.append(done)


def quiet_game():
    """No guards, so standing still uses little energy and nothing happens."""
    return Game(with_security=False)


class TestTimeout(unittest.TestCase):
    def test_limit_is_5000(self):
        self.assertEqual(train_thief.MAX_STEPS, 5000)
        self.assertEqual(MAX_EPISODE_STEPS, 5000)

    def test_energy_runs_out_before_the_limit(self):
        game, agent = quiet_game(), Waiter()
        _reward, status = train_thief.play_one_game(game, agent)
        self.assertEqual(status, STATUS_EXHAUSTED)
        self.assertLess(game.tick, MAX_EPISODE_STEPS)

    @mock.patch.object(train_thief, "MAX_STEPS", 50)    # small limit, same rule
    def test_long_game_is_recorded_as_timeout(self):
        game, agent = quiet_game(), Waiter()
        _reward, status = train_thief.play_one_game(game, agent)
        self.assertEqual(status, STATUS_TIMEOUT)
        self.assertTrue(game.is_over())
        self.assertEqual(game.tick, 50)
        # truncated, not finished: learning still looks at the next state
        self.assertFalse(agent.done_flags[-1])

    def test_finished_game_is_not_relabelled(self):
        game = Game()
        game.status = STATUS_CAUGHT
        game.mark_timeout()
        self.assertEqual(game.status, STATUS_CAUGHT)

    def test_running_game_can_be_cut_off(self):
        game = Game()
        self.assertEqual(game.status, STATUS_PLAYING)
        game.mark_timeout()
        self.assertEqual(game.status, STATUS_TIMEOUT)
        self.assertTrue(game.step(ACTION_WAIT)[2])

    def test_every_episode_is_counted(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            agent = train_thief.train(episodes=7, report_every=3, seeds=[101, 202])
        self.assertEqual(sum(agent.outcome_counts.values()), 7)
        self.assertIn("timeout", output.getvalue())
        self.assertIn("Games    7-7", output.getvalue())      # the last short block

    def test_evaluation_counts_and_does_not_learn(self):
        agent = ThiefAgent()
        counts = train_thief.evaluate(agent, seeds=[17, 18], episodes=4)
        self.assertEqual(sum(counts.values()), 4)
        self.assertTrue(all(v == 0.0 for row in agent.table.q.values() for v in row.values()))


if __name__ == "__main__":
    unittest.main()
