"""
train_thief.py - Lets the thief play many games by itself and learn.
No window and no keyboard: the agent plays through game.step().

    python -m ai.train_thief                          the fixed demo vault
    python -m ai.train_thief --seed 101               one generated vault
    python -m ai.train_thief --split train --vaults 50    50 training vaults in turn
    python -m ai.train_thief --evaluate thief_q_table.pkl --split test --vaults 20
"""

import argparse

from environment.game import (
    Game, STATUS_WON, STATUS_CAUGHT, STATUS_EXHAUSTED, STATUS_TIMEOUT,
)
from environment.seeds import seeds_for_split, split_of_seed, SPLITS, SPLIT_TRAIN
from ai.thief_goal_agent import ThiefGoalAgent

MAX_STEPS = 5000     # a game is stopped after this many moves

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
    game.mark_timeout()              # does nothing if the game already ended
    return total_reward, game.status


def empty_counts():
    return {outcome: 0 for outcome in OUTCOMES}


def describe_counts(counts):
    return (f"escaped {counts[STATUS_WON]:>3} | "
            f"caught {counts[STATUS_CAUGHT]:>3} | "
            f"out of energy {counts[STATUS_EXHAUSTED]:>3} | "
            f"timeout {counts[STATUS_TIMEOUT]:>3}")


def train(episodes=2000, report_every=100, seeds=None, agent=None):
    """
    Play many games in a row and print a progress line every few games.

    seeds   None = the fixed demo vault, or a list of vault seeds to use in turn.
    The totals for the whole run are stored in agent.outcome_counts.
    """

    game = Game()
    if agent is None:
        agent = ThiefGoalAgent()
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
    agent.attach(game)
    counts = empty_counts()
    for episode in range(episodes):
        seed = None if seeds is None else seeds[episode % len(seeds)]
        _total, status = play_one_game(game, agent, learn=False, seed=seed)
        counts[status] += 1
    return counts


def main():
    parser = argparse.ArgumentParser(description="Train or test the Q-learning thief.")
    parser.add_argument("--episodes", type=int, default=2000)
    parser.add_argument("--seed", type=int, help="use this one vault seed")
    parser.add_argument("--split", choices=SPLITS, help="use seeds from this group")
    parser.add_argument("--vaults", type=int, default=100, help="how many seeds from the group")
    parser.add_argument("--evaluate", metavar="Q_TABLE", help="test a saved table, no learning")
    parser.add_argument("--save", default="thief_goal_q_table.pkl")
    options = parser.parse_args()

    seeds = None
    if options.seed is not None:
        seeds = [options.seed]
        if not options.evaluate and split_of_seed(options.seed) != SPLIT_TRAIN:
            print(f"Warning: seed {options.seed} belongs to the "
                  f"{split_of_seed(options.seed)} group. Do not use it to report "
                  "results on unseen vaults after learning on it.")
    elif options.split:
        seeds = seeds_for_split(options.split, options.vaults)

    if options.evaluate:
        agent = ThiefGoalAgent()
        agent.load(options.evaluate)
        counts = evaluate(agent, seeds, options.episodes)
        print(f"Evaluation of {options.episodes} games | {describe_counts(counts)}")
        return

    if options.split and options.split != SPLIT_TRAIN:
        parser.error("Learning on validation or test seeds would leak them. "
                     "Use --split train, or add --evaluate.")
    agent = train(episodes=options.episodes, seeds=seeds)
    agent.save(options.save)
    print("Saved the notebook to " + options.save)


if __name__ == "__main__":
    main()
