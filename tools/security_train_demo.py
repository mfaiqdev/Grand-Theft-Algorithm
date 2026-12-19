"""
security_train_demo.py - Train the Security AI and compare it with "no AI".

Run:   python -m tools.security_train_demo

Security learns on TRAIN vaults only, against WEAK scripted guards (so there
is room to improve), then is tested on TEST vaults it has never seen.  The same
test vaults are also played with security doing nothing (always WAIT) so the
numbers have something to be compared with.  Finally the trained AI is tested
against the NORMAL guards too, to check it does not only work on weak ones.
"""

import random

from ai.security_agent import SecurityAgent
from ai import security_training
from ai.security_state import describe_state
from environment.game import SECURITY_ACTION_NAMES

TRAIN_ROUNDS = 5
GAMES_PER_ROUND = 600
TEST_GAMES = 150


def show(title, result):
    print(f"  {title:<22} catch rate {result['catch_rate']:.0%}   "
          f"avg steps {result['avg_steps']:.0f}   "
          f"avg reward {result['avg_reward']:+.1f}")


def main():
    random.seed(1)
    agent = SecurityAgent(epsilon_decay=0.999)   # explore slowly: many games
    weak, normal = security_training.GUARDS_WEAK, security_training.GUARDS_NORMAL

    print(f"WEAK guards, {TEST_GAMES} vaults the AI never trains on:")
    show("security does nothing", security_training.evaluate(
        agent, TEST_GAMES, always_wait=True, guards=weak))
    show("before training", security_training.evaluate(
        agent, TEST_GAMES, guards=weak))

    print("\nTraining (weak guards):")
    for number in range(1, TRAIN_ROUNDS + 1):
        rate = security_training.train(
            agent, GAMES_PER_ROUND, first_seed=(number - 1) * 100000,
            guards=weak)
        print(f"  round {number}: {GAMES_PER_ROUND} games, catch rate "
              f"{rate:.0%}, explore chance {agent.table.epsilon:.3f}")

    print("\nAfter training, WEAK guards:")
    show("trained security", security_training.evaluate(
        agent, TEST_GAMES, guards=weak))

    print("\nSame trained AI against NORMAL guards:")
    show("security does nothing", security_training.evaluate(
        agent, TEST_GAMES, always_wait=True, guards=normal))
    show("trained security", security_training.evaluate(
        agent, TEST_GAMES, guards=normal))

    print(f"\nThe notebook now has {len(agent.table.q)} situations. "
          "Some of them:")
    for state in list(agent.table.q)[:4]:
        best = agent.table.best_action(state)
        print(f"  {describe_state(state)}  ->  {SECURITY_ACTION_NAMES[best]}")


if __name__ == "__main__":
    main()
