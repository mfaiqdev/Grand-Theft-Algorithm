"""Tests for the Security AI (Stage 4): the agent and the training loop."""

import os
import tempfile
import random
import unittest

from ai.security_agent import SecurityAgent, SECURITY_ACTIONS
from ai import security_training
from environment.game import (
    STATUS_CAUGHT, STATUS_WON, STATUS_EXHAUSTED, STATUS_TIMEOUT,
    SECURITY_WAIT, SECURITY_RAISE_ALERT,
)

STATE = (1, 0, 2, 3, 0, 1)
NEXT_STATE = (1, 2, 2, 3, 1, 0)


class SecurityAgentTests(unittest.TestCase):
    def test_the_agent_only_picks_known_actions(self):
        agent = SecurityAgent()
        for _ in range(50):
            self.assertIn(agent.choose_action(STATE), SECURITY_ACTIONS)

    def test_a_good_reward_makes_the_action_more_likely(self):
        agent = SecurityAgent(epsilon=0.0)
        for _ in range(20):
            agent.learn(STATE, SECURITY_RAISE_ALERT, 10.0, NEXT_STATE, True)
        self.assertEqual(agent.choose_action(STATE), SECURITY_RAISE_ALERT)

    def test_a_bad_reward_makes_the_action_less_likely(self):
        agent = SecurityAgent(epsilon=0.0)
        for _ in range(20):
            agent.learn(STATE, SECURITY_WAIT, -10.0, NEXT_STATE, True)
        self.assertNotEqual(agent.choose_action(STATE), SECURITY_WAIT)

    def test_without_exploring_the_agent_uses_what_it_learned(self):
        agent = SecurityAgent(epsilon=1.0)       # would explore every time
        for _ in range(20):
            agent.learn(STATE, SECURITY_RAISE_ALERT, 10.0, NEXT_STATE, True)
        self.assertEqual(agent.choose_action(STATE, explore=False),
                         SECURITY_RAISE_ALERT)

    def test_end_game_lowers_epsilon(self):
        agent = SecurityAgent(epsilon=0.3, epsilon_decay=0.5)
        agent.end_game()
        self.assertAlmostEqual(agent.table.epsilon, 0.15)

    def test_save_and_load_keep_the_learning(self):
        agent = SecurityAgent(epsilon=0.0)
        for _ in range(20):
            agent.learn(STATE, SECURITY_RAISE_ALERT, 10.0, NEXT_STATE, True)
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "security.pkl")
            agent.save(path)
            other = SecurityAgent(epsilon=0.0)
            other.load(path)
        self.assertEqual(other.choose_action(STATE), SECURITY_RAISE_ALERT)


class SecurityTrainingTests(unittest.TestCase):
    def test_one_game_ends_with_a_real_status(self):
        agent = SecurityAgent()
        result = security_training.play_game(agent, seed=5)
        status, steps = result["status"], result["steps"]
        self.assertIn(status, (STATUS_CAUGHT, STATUS_WON, STATUS_EXHAUSTED, STATUS_TIMEOUT,
                               "timeout"))
        self.assertGreater(steps, 0)

    def test_learning_games_fill_the_notebook(self):
        agent = SecurityAgent()
        security_training.play_game(agent, seed=5, learn=True)
        self.assertGreater(len(agent.table.q), 0)

    def test_testing_games_do_not_change_the_notebook(self):
        agent = SecurityAgent()
        security_training.play_game(agent, seed=5, learn=False)
        self.assertTrue(all(v == 0.0 for row in agent.table.q.values()
                            for v in row.values()))

    def test_evaluate_reports_the_numbers(self):
        result = security_training.evaluate(SecurityAgent(), 3)
        self.assertEqual(result["games"], 3)
        for key in ("caught", "escaped", "exhausted", "loot", "steps", "reward"):
            self.assertIn(key, result)
        total = result["caught"] + result["escaped"] + result["exhausted"]
        self.assertLessEqual(total, 1.0)

    def test_train_only_uses_training_vaults(self):
        from environment.seeds import split_of_seed
        seen = []
        original = security_training.play_game

        def spy(agent, seed, learn=True, always_wait=False, guards="normal",
                thief="random"):
            seen.append(seed)
            return original(agent, seed, learn, always_wait, guards, thief)

        security_training.play_game = spy
        try:
            security_training.train(SecurityAgent(), 4)
        finally:
            security_training.play_game = original
        self.assertEqual(len(seen), 4)
        self.assertTrue(all(split_of_seed(s) == "train" for s in seen))


class WeakGuardsTests(unittest.TestCase):
    def test_weak_guards_are_only_weak_inside_the_block(self):
        from environment import security
        normal = (security.GUARD_CHASE_INTERVAL, security.GUARD_GIVE_UP_TICKS)
        with security_training.guard_strength("weak"):
            self.assertEqual(security.GUARD_CHASE_INTERVAL,
                             security_training.WEAK_CHASE_INTERVAL)
            self.assertEqual(security.GUARD_GIVE_UP_TICKS,
                             security_training.WEAK_GIVE_UP_TICKS)
        self.assertEqual((security.GUARD_CHASE_INTERVAL,
                          security.GUARD_GIVE_UP_TICKS), normal)

    def test_the_real_settings_come_back_even_after_an_error(self):
        from environment import security
        normal = security.GUARD_CHASE_INTERVAL
        try:
            with security_training.guard_strength("weak"):
                raise RuntimeError("something broke")
        except RuntimeError:
            pass
        self.assertEqual(security.GUARD_CHASE_INTERVAL, normal)

    def test_an_unknown_strength_is_refused(self):
        with self.assertRaises(ValueError):
            with security_training.guard_strength("super"):
                pass

    def test_weak_guards_catch_the_thief_less_often(self):
        # The mission thief is used because a random thief is caught almost
        # every time, whatever the guards, so it cannot show a difference.
        agent = SecurityAgent()
        random.seed(1)
        normal = security_training.evaluate(agent, 30, always_wait=True,
                                            thief="mission")
        random.seed(1)
        weak = security_training.evaluate(agent, 30, always_wait=True,
                                          guards="weak", thief="mission")
        self.assertLess(weak["caught"], normal["caught"])


class MissionThiefTests(unittest.TestCase):
    def test_an_unknown_thief_kind_is_refused(self):
        with self.assertRaises(ValueError):
            security_training.make_thief(5, "genius")

    def test_the_mission_thief_follows_the_mission_and_stays_careful(self):
        thief = security_training.make_thief(5, "mission")
        self.assertGreater(thief.mission_share, 0.9)
        self.assertGreater(thief.caution, 0)

    def test_the_mission_thief_escapes_more_than_the_random_one(self):
        agent = SecurityAgent()
        random_thief = security_training.evaluate(
            agent, 40, always_wait=True, thief="random")
        mission_thief = security_training.evaluate(
            agent, 40, always_wait=True, thief="mission")
        self.assertGreater(mission_thief["escaped"], random_thief["escaped"])

    def test_play_game_reports_the_loot_taken(self):
        result = security_training.play_game(
            SecurityAgent(), 5, learn=False, always_wait=True, thief="mission")
        self.assertIn("loot", result)


if __name__ == "__main__":
    unittest.main()
