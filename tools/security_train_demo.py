"""
security_train_demo.py - Train the Security AI and compare it with "no AI".

Run:   python -m tools.security_train_demo

Security learns on TRAIN vaults only, then is tested on TEST vaults it has
never seen. The same test vaults are also played with security doing nothing
(always WAIT) so the numbers have something to be compared with.
"""

import random

from ai.security_agent import SecurityAgent
from ai import security_training
from ai.security_state import describe_state
from environment.game import SECURITY_ACTION_NAMES

TRAIN_ROUNDS = 5
GAMES_PER_ROUND = 100
TEST_GAMES = 40


def show(title, result):
    print(f"  {title:<22} catch rate {result['catch_rate']:.0%}   "
          f"avg steps {result['avg_steps']:.0f}   "
          f"avg reward {result['avg_reward']:+.1f}")


def main():
    random.seed(1)
    agent = SecurityAgent()

    print(f"Testing on {TEST_GAMES} vaults the AI never trains on:")
    show("security does nothing", security_training.evaluate(
        agent, TEST_GAMES, always_wait=True))
    show("before training", security_training.evaluate(agent, TEST_GAMES))

    print("\nTraining:")
    for number in range(1, TRAIN_ROUNDS + 1):
        rate = security_training.train(
            agent, GAMES_PER_ROUND, first_seed=(number - 1) * 100000)
        print(f"  round {number}: {GAMES_PER_ROUND} games, catch rate "
              f"{rate:.0%}, explore chance {agent.table.epsilon:.3f}")

    print("\nAfter training:")
    show("trained security", security_training.evaluate(agent, TEST_GAMES))

    print(f"\nThe notebook now has {len(agent.table.q)} situations. "
          "Some of them:")
    for state in list(agent.table.q)[:4]:
        best = agent.table.best_action(state)
        print(f"  {describe_state(state)}  ->  {SECURITY_ACTION_NAMES[best]}")


if __name__ == "__main__":
    main()
