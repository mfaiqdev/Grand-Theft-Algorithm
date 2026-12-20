"""
alternating_demo.py - A SMALL demo of alternating training.

Run:   python -m tools.alternating_demo

Security (ai/security_agent.py) and Sarah's thief (ai/thief_goal_agent.py) take
turns learning.  Then both are tested on vaults they never trained on, with the
same games also played with security doing nothing, for comparison.

This is a short rehearsal to show the loop works, NOT a final result: both sides
need far more games than this to learn well.
"""

import random

from ai.alternating_training import alternate, evaluate
from ai.security_agent import SecurityAgent
from ai.thief_goal_agent import ThiefGoalAgent
from environment.game import STATUS_WON, STATUS_CAUGHT, STATUS_EXHAUSTED, STATUS_TIMEOUT

ROUNDS = 2
GAMES_PER_PHASE = 10
TEST_GAMES = 10


def line(rates):
    return (f"escaped {rates[STATUS_WON]:.0%} | caught {rates[STATUS_CAUGHT]:.0%} | "
            f"out of energy {rates[STATUS_EXHAUSTED]:.0%} | "
            f"timeout {rates[STATUS_TIMEOUT]:.0%}")


def main():
    random.seed(1)
    security = SecurityAgent(epsilon_decay=0.998)
    thief = ThiefGoalAgent()

    def report(number, who, counts):
        games = sum(counts.values())
        print(f"  round {number}, {who:<8} learning: {games} games, thief "
              f"escaped {counts[STATUS_WON]}, caught {counts[STATUS_CAUGHT]}, "
              f"out of energy {counts[STATUS_EXHAUSTED]}, "
              f"timeout {counts[STATUS_TIMEOUT]}")

    print("Training in turns:")
    alternate(security, thief, ROUNDS, GAMES_PER_PHASE, report)

    print(f"\nTest on {TEST_GAMES} vaults they never trained on:")
    print("  security does nothing:", line(evaluate(
        security, thief, TEST_GAMES, security_does_nothing=True)))
    print("  trained security     :", line(evaluate(security, thief, TEST_GAMES)))


if __name__ == "__main__":
    main()
