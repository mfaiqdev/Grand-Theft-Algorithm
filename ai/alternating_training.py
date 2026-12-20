"""
alternating_training.py - Security and the thief take turns learning.

    round 1:  security learns for a while, the thief is FROZEN
              the thief learns for a while,  security is FROZEN
    round 2:  ... and so on

"Frozen" means the agent still plays, but it only uses what it already knows:
no random exploring and no learning.  Taking turns keeps things steady, because
each side learns against an opponent that is not changing under its feet.

This file does not depend on how the thief works inside.  Any thief object
works if it has the three methods that ai/q_learning-style agents have:

    choose_action(state, explore=True)           -> a thief action
    learn(state, action, reward, next_state, done)
    end_episode()

(Sarah's ThiefGoalAgent has them.)  Nothing here changes the thief or the
game; the thief's own reward comes from game.step(), as in ai/train_thief.py.
"""

from ai.security_reward import security_reward
from ai.security_state import get_security_state
from environment.game import (
    Game, SECURITY_WAIT, STATUS_CAUGHT, STATUS_WON, STATUS_EXHAUSTED,
    STATUS_TIMEOUT,
)
from environment.seeds import seeds_for_split

MAX_STEPS = 600            # a game that lasts this long is stopped

OUTCOMES = (STATUS_WON, STATUS_CAUGHT, STATUS_EXHAUSTED, STATUS_TIMEOUT)


def play_game(seed, security, thief, learn_security=False, learn_thief=False,
              security_does_nothing=False, max_steps=MAX_STEPS):
    """
    Play ONE game with both sides.  Returns the status the game ended with
    ("won" = the thief escaped, "caught", "exhausted" or "timeout").

    learn_security / learn_thief   that side explores and updates its notebook
    security_does_nothing          security always waits (the "no AI" comparison)
    """
    game = Game(seed=seed)
    thief_state = game.get_state()

    for _ in range(max_steps):
        security_state = get_security_state(game)
        if security_does_nothing:
            security_action = SECURITY_WAIT
        else:
            security_action = security.choose_action(
                security_state, explore=learn_security)
        thief_action = thief.choose_action(thief_state, explore=learn_thief)

        next_thief_state, thief_reward, done, info = game.step(
            thief_action, security_action)

        if learn_thief:
            thief.learn(thief_state, thief_action, thief_reward,
                        next_thief_state, done)
        if learn_security and not security_does_nothing:
            security.learn(
                security_state, security_action,
                security_reward(game, info, security_action),
                get_security_state(game), done)

        thief_state = next_thief_state
        if done:
            break

    game.mark_timeout()                  # does nothing if the game already ended
    if learn_thief:
        thief.end_episode()
    if learn_security and not security_does_nothing:
        security.end_game()
    return game.status


def run_games(seeds, security, thief, **options):
    """Play one game per seed and count how each one ended."""
    counts = {outcome: 0 for outcome in OUTCOMES}
    for seed in seeds:
        counts[play_game(seed, security, thief, **options)] += 1
    return counts


def rates(counts):
    """Counts -> the share of games that ended each way."""
    total = sum(counts.values()) or 1
    return {outcome: counts[outcome] / total for outcome in counts}


def alternate(security, thief, rounds, games_per_phase, report=None,
              max_steps=MAX_STEPS):
    """
    Take turns: security learns, then the thief learns, 'rounds' times.

    Both phases use TRAIN vaults only (the seeds keep moving on, so every game
    is a new vault).  After each phase 'report(round, who, counts)' is called,
    if given, with how the games of that phase ended.
    """
    first_seed = 0
    for number in range(1, rounds + 1):
        for who in ("security", "thief"):
            seeds = seeds_for_split("train", games_per_phase, first_seed)
            first_seed += 100_000
            learning_security = who == "security"
            counts = run_games(
                seeds, security, thief,
                learn_security=learning_security,
                learn_thief=not learning_security, max_steps=max_steps)
            if report:
                report(number, who, counts)


def evaluate(security, thief, games, split="test", security_does_nothing=False,
             max_steps=MAX_STEPS):
    """Both sides frozen, on vaults they never trained on. Returns the rates."""
    seeds = seeds_for_split(split, games)
    return rates(run_games(seeds, security, thief, max_steps=max_steps,
                           security_does_nothing=security_does_nothing))
