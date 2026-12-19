"""
security_training.py - Play games so the Security AI can learn (Stage 4).

One game = one vault (chosen by seed) + a scripted practice thief
(ml/simulation_thief.py).  Each step:

    state  = what security sees now
    action = what security chooses
    game.step(thief_move, action)
    reward = how good that step was
    agent learns from (state, action, reward, next_state)
"""

import random
from contextlib import contextmanager

from environment import security as guard_settings
from ai.security_reward import security_reward
from ai.security_state import get_security_state
from environment.game import Game, SECURITY_WAIT, STATUS_CAUGHT
from environment.seeds import seeds_for_split
from ml.simulation_thief import SimulationThief

MAX_STEPS = 600      # a game that lasts this long is stopped (same as the ML data)

# "weak" guards chase more slowly and give up sooner, so that security has
# room to improve.  Only used while training and testing, never in the real game.
GUARDS_NORMAL = "normal"
GUARDS_WEAK = "weak"
WEAK_CHASE_INTERVAL = 4     # normal is 2 (a guard steps every 4 ticks, not 2)
WEAK_GIVE_UP_TICKS = 4      # normal is 10


@contextmanager
def guard_strength(guards):
    """
    Use normal or weak guards inside a 'with' block, then put the real
    settings back, even if something goes wrong.
    """
    if guards not in (GUARDS_NORMAL, GUARDS_WEAK):
        raise ValueError("guards must be 'normal' or 'weak', not " + repr(guards))
    old = (guard_settings.GUARD_CHASE_INTERVAL, guard_settings.GUARD_GIVE_UP_TICKS)
    if guards == GUARDS_WEAK:
        guard_settings.GUARD_CHASE_INTERVAL = WEAK_CHASE_INTERVAL
        guard_settings.GUARD_GIVE_UP_TICKS = WEAK_GIVE_UP_TICKS
    try:
        yield
    finally:
        guard_settings.GUARD_CHASE_INTERVAL, guard_settings.GUARD_GIVE_UP_TICKS = old


def play_game(agent, seed, learn=True, always_wait=False, guards=GUARDS_NORMAL):
    """
    Play one game. Returns (status, steps, total_reward).

    learn=True       the agent explores and updates its notebook
    learn=False      the agent only uses what it learned (for testing)
    always_wait=True security does nothing (the "no AI" comparison)
    guards           "normal" or "weak" scripted guards
    """
    with guard_strength(guards):
        return _play(agent, seed, learn, always_wait)


def _play(agent, seed, learn, always_wait):
    game = Game(seed=seed)
    thief = SimulationThief(random.Random(f"thief-{seed}"))
    total = 0.0

    while not game.is_over() and game.tick < MAX_STEPS:
        state = get_security_state(game)
        if always_wait:
            action = SECURITY_WAIT
        else:
            action = agent.choose_action(state, explore=learn)

        _, _, done, info = game.step(thief.choose_action(game), action)
        reward = security_reward(game, info, action)
        total += reward

        if learn and not always_wait:
            agent.learn(state, action, reward, get_security_state(game), done)

    game.mark_timeout()
    if learn and not always_wait:
        agent.end_game()
    return game.status, game.tick, total


def train(agent, games, first_seed=0, guards=GUARDS_NORMAL):
    """Play 'games' games on TRAIN vaults only. Returns the catch rate."""
    seeds = seeds_for_split("train", games, first_seed)
    caught = 0
    for seed in seeds:
        status, _, _ = play_game(agent, seed, learn=True, guards=guards)
        caught += status == STATUS_CAUGHT
    return caught / len(seeds)


def evaluate(agent, games, split="test", always_wait=False,
             guards=GUARDS_NORMAL):
    """Play on vaults the agent never trained on. Returns a result dictionary."""
    seeds = seeds_for_split(split, games)
    caught, steps, reward = 0, 0, 0.0
    for seed in seeds:
        status, tick, total = play_game(agent, seed, learn=False,
                                        always_wait=always_wait, guards=guards)
        caught += status == STATUS_CAUGHT
        steps += tick
        reward += total
    n = len(seeds)
    return {"games": n, "catch_rate": caught / n,
            "avg_steps": steps / n, "avg_reward": reward / n}
