"""Tests for the security reward."""

import unittest

from ai.security_reward import (
    security_reward, REWARD_THIEF_CAUGHT, REWARD_THIEF_IN_SIGHT,
    PENALTY_LOOT_STOLEN, PENALTY_THIEF_ESCAPED, PENALTY_ACTION,
    REWARD_THIEF_EXHAUSTED,
)
from environment.game import (
    Game, ACTION_WAIT, STATUS_CAUGHT, STATUS_WON, EVENT_LOOT_COLLECTED,
    SECURITY_WAIT, SECURITY_RAISE_ALERT,
)


class FakeGame:
    """Just the three things the reward looks at."""
    def __init__(self, status="playing", seen_now=False):
        self.status = status
        self.seen_now = seen_now


def reward(status="playing", seen=False, events=(), action=SECURITY_WAIT):
    return security_reward(FakeGame(status, seen), {"events": list(events)}, action)


class TestSecurityReward(unittest.TestCase):
    def test_quiet_tick_is_worth_nothing(self):
        self.assertEqual(reward(), 0.0)

    def test_catching_the_thief_is_the_best_result(self):
        self.assertEqual(reward(STATUS_CAUGHT), REWARD_THIEF_CAUGHT)

    def test_escape_and_stolen_loot_are_penalised(self):
        self.assertEqual(reward(STATUS_WON), PENALTY_THIEF_ESCAPED)
        self.assertEqual(reward(events=[EVENT_LOOT_COLLECTED]), PENALTY_LOOT_STOLEN)

    def test_seeing_the_thief_gives_a_few_points(self):
        self.assertEqual(reward(seen=True), REWARD_THIEF_IN_SIGHT)

    def test_actions_cost_a_little_but_waiting_is_free(self):
        self.assertEqual(reward(action=SECURITY_RAISE_ALERT), PENALTY_ACTION)
        self.assertEqual(reward(action=SECURITY_WAIT), 0.0)
        self.assertEqual(reward(action=None), 0.0)

    def test_works_with_a_real_game(self):
        game = Game(with_security=False)
        _, _, _, info = game.step(ACTION_WAIT, SECURITY_RAISE_ALERT)
        self.assertEqual(security_reward(game, info, SECURITY_RAISE_ALERT), PENALTY_ACTION)


class TestRewardBalance(unittest.TestCase):
    def test_delaying_the_thief_is_as_good_as_catching_him(self):
        # either way the thief does not get out with the loot
        self.assertEqual(REWARD_THIEF_EXHAUSTED, REWARD_THIEF_CAUGHT)

    def test_escaping_is_worse_than_just_losing_some_loot(self):
        self.assertLess(PENALTY_THIEF_ESCAPED, PENALTY_LOOT_STOLEN)

    def test_every_good_ending_beats_every_bad_one(self):
        self.assertGreater(min(REWARD_THIEF_CAUGHT, REWARD_THIEF_EXHAUSTED),
                           max(PENALTY_THIEF_ESCAPED, PENALTY_LOOT_STOLEN))


if __name__ == "__main__":
    unittest.main()
