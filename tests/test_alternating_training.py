"""
Tests for ai/alternating_training.py.

These use a tiny fake thief, not Sarah's agent, so they keep passing whatever
changes inside her thief.  The fake only has the three methods the loop needs.
"""

import unittest

from ai import alternating_training as alt
from ai.security_agent import SecurityAgent
from environment.game import ACTION_WAIT, SECURITY_WAIT
from environment.seeds import split_of_seed

SHORT = 25          # steps per game, so the tests stay fast


def nothing_learned(security):
    """Looking up a situation adds a row of zeros; learning changes a score."""
    return all(score == 0.0 for row in security.table.q.values()
               for score in row.values())


class FakeThief:
    """Always waits, and writes down how it was used."""

    def __init__(self):
        self.explore_flags = []
        self.learn_calls = 0
        self.episodes_ended = 0

    def choose_action(self, state, explore=True):
        self.explore_flags.append(explore)
        return ACTION_WAIT

    def learn(self, state, action, reward, next_state, done):
        self.learn_calls += 1

    def end_episode(self):
        self.episodes_ended += 1


class PlayGameTests(unittest.TestCase):
    def test_a_game_ends_with_a_known_status(self):
        status = alt.play_game(5, SecurityAgent(), FakeThief(), max_steps=SHORT)
        self.assertIn(status, alt.OUTCOMES)

    def test_a_frozen_thief_neither_explores_nor_learns(self):
        thief = FakeThief()
        alt.play_game(5, SecurityAgent(), thief, learn_security=True,
                      max_steps=SHORT)
        self.assertEqual(thief.learn_calls, 0)
        self.assertEqual(thief.episodes_ended, 0)
        self.assertFalse(any(thief.explore_flags))

    def test_a_learning_thief_explores_and_learns(self):
        thief = FakeThief()
        alt.play_game(5, SecurityAgent(), thief, learn_thief=True,
                      max_steps=SHORT)
        self.assertGreater(thief.learn_calls, 0)
        self.assertEqual(thief.episodes_ended, 1)
        self.assertTrue(all(thief.explore_flags))

    def test_a_frozen_security_does_not_change_its_notebook(self):
        security = SecurityAgent()
        alt.play_game(5, security, FakeThief(), learn_thief=True,
                      max_steps=SHORT)
        self.assertTrue(nothing_learned(security))

    def test_a_learning_security_fills_its_notebook(self):
        security = SecurityAgent()
        alt.play_game(5, security, FakeThief(), learn_security=True,
                      max_steps=SHORT)
        self.assertFalse(nothing_learned(security))

    def test_security_that_does_nothing_never_learns(self):
        security = SecurityAgent()
        alt.play_game(5, security, FakeThief(), learn_security=True,
                      security_does_nothing=True, max_steps=SHORT)
        self.assertTrue(nothing_learned(security))


class AlternateTests(unittest.TestCase):
    def test_the_two_sides_really_take_turns(self):
        security, thief = SecurityAgent(), FakeThief()
        phases = []
        scores = []

        def report(number, who, counts):
            phases.append((number, who, sum(counts.values()), thief.learn_calls,
                           not nothing_learned(security)))
            scores.append({k: dict(v) for k, v in security.table.q.items()
                           if any(v.values())})        # only rows with a real score

        alt.alternate(security, thief, rounds=2, games_per_phase=2,
                      report=report, max_steps=SHORT)

        self.assertEqual([(n, who) for n, who, *_ in phases],
                         [(1, "security"), (1, "thief"),
                          (2, "security"), (2, "thief")])
        self.assertTrue(all(games == 2 for _, _, games, *_ in phases))
        # while security learned, the thief's learn count did not move
        self.assertEqual(phases[0][3], 0)
        self.assertTrue(phases[0][4])                # security learned something
        # while the thief learned, no security score changed
        self.assertEqual(scores[1], scores[0])
        self.assertGreater(phases[1][3], 0)

    def test_training_only_uses_training_vaults(self):
        seen = []
        original = alt.play_game

        def spy(seed, *args, **options):
            seen.append(seed)
            return original(seed, *args, **options)

        alt.play_game = spy
        try:
            alt.alternate(SecurityAgent(), FakeThief(), rounds=1,
                          games_per_phase=3, max_steps=SHORT)
        finally:
            alt.play_game = original
        self.assertEqual(len(seen), 6)
        self.assertTrue(all(split_of_seed(seed) == "train" for seed in seen))


class EvaluateTests(unittest.TestCase):
    def test_evaluate_gives_shares_that_add_up_to_one(self):
        result = alt.evaluate(SecurityAgent(), FakeThief(), 3, max_steps=SHORT)
        self.assertAlmostEqual(sum(result.values()), 1.0)
        self.assertEqual(set(result), set(alt.OUTCOMES))

    def test_evaluate_does_not_teach_anyone(self):
        security, thief = SecurityAgent(), FakeThief()
        alt.evaluate(security, thief, 2, max_steps=SHORT)
        self.assertEqual(thief.learn_calls, 0)
        self.assertTrue(nothing_learned(security))

    def test_evaluate_uses_test_vaults(self):
        seen = []
        original = alt.play_game

        def spy(seed, *args, **options):
            seen.append(seed)
            return original(seed, *args, **options)

        alt.play_game = spy
        try:
            alt.evaluate(SecurityAgent(), FakeThief(), 3, max_steps=SHORT)
        finally:
            alt.play_game = original
        self.assertTrue(all(split_of_seed(seed) == "test" for seed in seen))

    def test_rates_turns_counts_into_shares(self):
        shares = alt.rates({"won": 1, "caught": 3, "exhausted": 0, "timeout": 0})
        self.assertEqual(shares["caught"], 0.75)


if __name__ == "__main__":
    unittest.main()
