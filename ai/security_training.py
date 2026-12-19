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
from environment.game import (
    Game, SECURITY_WAIT, STATUS_CAUGHT, STATUS_WON, STATUS_EXHAUSTED,
)
from environment.seeds import seeds_for_split
from ml.simulation_thief import SimulationThief

MAX_STEPS = 600      # a game that lasts this long is stopped (same as the ML data)

# Which practice thief security plays against.
#   random  - wanders, makes random moves, often reckless (the original one)
#   mission - goes straight for key -> door -> loot -> exit and avoids guards,
#             so it actually tries to escape.  It is still a SCRIPT, not Sarah's
#             learning thief.
THIEF_RANDOM = "random"
THIEF_MISSION = "mission"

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


def make_thief(seed, kind=THIEF_RANDOM):
    """The scripted practice thief for one game."""
    if kind not in (THIEF_RANDOM, THIEF_MISSION):
        raise ValueError("thief must be 'random' or 'mission', not " + repr(kind))
    thief = SimulationThief(random.Random(f"thief-{seed}"))
    if kind == THIEF_MISSION:
        thief.mission_share = 0.95       # almost always follows the mission
        thief.caution = 12.0             # keeps away from guards and cameras
        thief.random_move_chance = 0.03
        thief.wait_chance = 0.0
    return thief


def play_game(agent, seed, learn=True, always_wait=False, guards=GUARDS_NORMAL,
              thief=THIEF_RANDOM):
    """
    Play one game. Returns a dictionary:
        {"status", "steps", "reward", "loot"}   (loot = what the thief took)

    learn=True       the agent explores and updates its notebook
    learn=False      the agent only uses what it learned (for testing)
    always_wait=True security does nothing (the "no AI" comparison)
    guards           "normal" or "weak" scripted guards
    thief            "random" or "mission" scripted thief
    """
    with guard_strength(guards):
        return _play(agent, seed, learn, always_wait, thief)


def _play(agent, seed, learn, always_wait, thief_kind):
    game = Game(seed=seed)
    thief = make_thief(seed, thief_kind)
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
    return {"status": game.status, "steps": game.tick, "reward": total,
            "loot": game.thief.loot_count}


def train(agent, games, first_seed=0, guards=GUARDS_NORMAL,
          thief=THIEF_RANDOM):
    """Play 'games' games on TRAIN vaults only. Returns the thief's escape rate."""
    seeds = seeds_for_split("train", games, first_seed)
    escaped = 0
    for seed in seeds:
        result = play_game(agent, seed, learn=True, guards=guards, thief=thief)
        escaped += result["status"] == STATUS_WON
    return escaped / len(seeds)


def evaluate(agent, games, split="test", always_wait=False,
             guards=GUARDS_NORMAL, thief=THIEF_RANDOM):
    """
    Play on vaults the agent never trained on. Returns the results:
        caught / escaped / exhausted   share of games ending that way
        loot       average loot the thief took
        steps      average game length
        reward     average security reward
    """
    seeds = seeds_for_split(split, games)
    counts = {STATUS_CAUGHT: 0, STATUS_WON: 0, STATUS_EXHAUSTED: 0}
    steps, reward, loot = 0, 0.0, 0
    for seed in seeds:
        result = play_game(agent, seed, learn=False, always_wait=always_wait,
                           guards=guards, thief=thief)
        if result["status"] in counts:
            counts[result["status"]] += 1
        steps += result["steps"]
        reward += result["reward"]
        loot += result["loot"]
    n = len(seeds)
    return {"games": n,
            "caught": counts[STATUS_CAUGHT] / n,
            "escaped": counts[STATUS_WON] / n,
            "exhausted": counts[STATUS_EXHAUSTED] / n,
            "loot": loot / n, "steps": steps / n, "reward": reward / n}
