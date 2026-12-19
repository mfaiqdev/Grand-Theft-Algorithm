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

from ai.security_reward import security_reward
from ai.security_state import get_security_state
from environment.game import Game, SECURITY_WAIT, STATUS_CAUGHT
from environment.seeds import seeds_for_split
from ml.simulation_thief import SimulationThief

MAX_STEPS = 600      # a game that lasts this long is stopped (same as the ML data)


def play_game(agent, seed, learn=True, always_wait=False):
    """
    Play one game. Returns (status, steps, total_reward).

    learn=True       the agent explores and updates its notebook
    learn=False      the agent only uses what it learned (for testing)
    always_wait=True security does nothing (the "no AI" comparison)
    """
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


def train(agent, games, first_seed=0):
    """Play 'games' games on TRAIN vaults only. Returns the catch rate."""
    seeds = seeds_for_split("train", games, first_seed)
    caught = 0
    for seed in seeds:
        status, _, _ = play_game(agent, seed, learn=True)
        caught += status == STATUS_CAUGHT
    return caught / len(seeds)


def evaluate(agent, games, split="test", always_wait=False):
    """Play on vaults the agent never trained on. Returns a result dictionary."""
    seeds = seeds_for_split(split, games)
    caught, steps, reward = 0, 0, 0.0
    for seed in seeds:
        status, tick, total = play_game(agent, seed, learn=False,
                                        always_wait=always_wait)
        caught += status == STATUS_CAUGHT
        steps += tick
        reward += total
    n = len(seeds)
    return {"games": n, "catch_rate": caught / n,
            "avg_steps": steps / n, "avg_reward": reward / n}
