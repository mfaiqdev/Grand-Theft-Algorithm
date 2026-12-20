"""
train_thief.py - Lets the thief play many games by itself and learn.
No window and no keyboard: the agent plays through game.step().

    python -m ai.train_thief                          the fixed demo vault
    python -m ai.train_thief --seed 101               one generated vault
    python -m ai.train_thief --split train --vaults 50    50 training vaults in turn
    python -m ai.train_thief --evaluate thief_goal_q_table.pkl --split test --vaults 20
"""

import argparse
import random
from pathlib import Path

from environment.game import (
    Game,
    STATUS_WON,
    STATUS_CAUGHT,
    STATUS_EXHAUSTED,
    STATUS_TIMEOUT,
)
from environment.seeds import seeds_for_split, split_of_seed, SPLITS, SPLIT_TRAIN
from ai.thief_goal_agent import ThiefGoalAgent

MAX_STEPS = 5000  # a game is stopped after this many moves

# Every way a game can end
OUTCOMES = (STATUS_WON, STATUS_CAUGHT, STATUS_EXHAUSTED, STATUS_TIMEOUT)


def play_one_game(game, agent, learn=True, seed=None):
    """
    Play one full game. Returns (total reward, how it ended).

    A game that reaches MAX_STEPS ends with the status "timeout".  For
    learning, the last move is NOT marked as "done": the game was only cut off,
    so the situation it reached still had a future.
    """
    state = game.reset(seed=seed)
    total_reward = 0.0
    for _ in range(MAX_STEPS):
        action = agent.choose_action(state, explore=learn)
        next_state, reward, done, info = game.step(action)
        if learn:
            agent.learn(state, action, reward, next_state, done)
        total_reward += reward
        state = next_state
        if done:
            break
    game.mark_timeout()  # does nothing if the game already ended
    return total_reward, game.status


def empty_counts():
    return {outcome: 0 for outcome in OUTCOMES}


def describe_counts(counts):
    return (
        f"escaped {counts[STATUS_WON]:>3} | "
        f"caught {counts[STATUS_CAUGHT]:>3} | "
        f"out of energy {counts[STATUS_EXHAUSTED]:>3} | "
        f"timeout {counts[STATUS_TIMEOUT]:>3}"
    )


def train(
    episodes=2000, report_every=100, seeds=None, agent=None, save=None, interval=50
):
    """
    Play many games in a row and print a progress line every few games.

    seeds   None = the fixed demo vault, or a list of vault seeds to use in turn.
    The totals for the whole run are stored in agent.outcome_counts.
    """

    game = Game()
    if agent is None:
        agent = ThiefGoalAgent()
    if hasattr(agent, "attach"):
        agent.attach(game)

    block_reward = 0.0
    block_games = 0
    block = empty_counts()
    totals = empty_counts()

    for episode in range(1, episodes + 1):
        seed = None if seeds is None else seeds[(episode - 1) % len(seeds)]
        total, status = play_one_game(game, agent, seed=seed)
        agent.end_episode()

        block_reward += total
        block_games += 1
        block[status] += 1
        totals[status] += 1

        if save and (episode % interval == 0 or episode == episodes):
            checkpoint(agent, save)

        # Report every full block, and also the last (shorter) block.
        if episode % report_every == 0 or episode == episodes:
            print(
                f"Games {episode - block_games + 1:>4}-{episode:<4} | "
                f"avg reward {block_reward / block_games:7.1f} | "
                f"{describe_counts(block)} | "
                f"epsilon {agent.table.epsilon:.2f}"
            )
            block_reward = 0.0
            block_games = 0
            block = empty_counts()

    print(f"Total of {episodes} games | {describe_counts(totals)}")
    agent.outcome_counts = totals
    return agent


def evaluate(agent, seeds=None, episodes=100):
    """Play with learning and exploration switched off. Returns the counts."""
    game = Game()
    if hasattr(agent, "attach"):
        agent.attach(game)
    counts = empty_counts()
    for episode in range(episodes):
        seed = None if seeds is None else seeds[episode % len(seeds)]
        _total, status = play_one_game(game, agent, learn=False, seed=seed)
        counts[status] += 1
    return counts


def checkpoint(agent, path):
    """An interrupted write leaves the previous checkpoint intact."""
    dest = Path(path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".tmp")
    agent.save(tmp)
    tmp.replace(dest)


def main():
    parser = argparse.ArgumentParser(description="Train or test the Q-learning thief.")
    parser.add_argument("--episodes", type=int)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--seed", type=int)
    mode.add_argument("--split", choices=SPLITS)
    parser.add_argument("--vaults", type=int, default=100)
    parser.add_argument("--first-seed", type=int, default=0)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--evaluate", metavar="Q_TABLE")
    source.add_argument("--resume", metavar="Q_TABLE")
    parser.add_argument("--save", default="thief_goal_q_table.pkl")
    parser.add_argument("--checkpoint-every", type=int, default=50)
    parser.add_argument("--rng", type=int, default=42)
    args = parser.parse_args()
    if args.episodes is None:
        args.episodes = args.vaults if args.evaluate else 1000
    if (
        min(args.episodes, args.vaults, args.checkpoint_every) < 1
        or args.first_seed < 0
    ):
        parser.error("Counts must be positive and first seed nonnegative")
    random.seed(args.rng)
    seeds = None
    if args.seed is not None:
        if args.seed < 0 or (
            not args.evaluate and split_of_seed(args.seed) != SPLIT_TRAIN
        ):
            parser.error("Use a nonnegative training seed for learning.")
        seeds = [args.seed]
    elif args.split:
        if not args.evaluate and args.split != SPLIT_TRAIN:
            parser.error("Validation and test splits are evaluation only.")
        seeds = seeds_for_split(args.split, args.vaults, args.first_seed)
    print(
        "Scripted security | distinct vaults:", min(args.episodes, len(seeds or [None]))
    )
    agent = ThiefGoalAgent()
    if args.evaluate:
        agent.load(args.evaluate)
        counts = evaluate(agent, seeds, args.episodes)
        print("Evaluation:", describe_counts(counts))
        return
    if args.resume:
        agent.load(args.resume)
    try:
        train(
            args.episodes,
            seeds=seeds,
            agent=agent,
            save=args.save,
            interval=args.checkpoint_every,
        )
    except KeyboardInterrupt:
        print("Interrupted. Saving current Q-values.")
        checkpoint(agent, args.save)
    print("Saved", args.save)


if __name__ == "__main__":
    main()
