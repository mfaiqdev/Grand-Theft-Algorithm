"""
security_train_demo.py - Train the Security AI and compare it with "no AI".

Run:   python -m tools.security_train_demo        (takes about 8 minutes)

Security learns on TRAIN vaults only, against WEAK scripted guards and the
mission-focused scripted thief (it goes for key -> door -> loot -> exit and
avoids guards).  It is then tested on TEST vaults it has never seen.  The same
test vaults are also played with security doing nothing (always WAIT) so the
numbers have something to be compared with.  The trained AI is also tested
against the NORMAL guards, and against the random thief, to check that the
result is not only true in one setting.

The most important number is "escaped": how often the thief got away.
"""


import random

from ai.security_agent import SecurityAgent
from ai import security_training

TRAIN_ROUNDS = 4
GAMES_PER_ROUND = 500
TEST_GAMES = 100


def show(title, result):
    print(f"  {title:<28} caught {result['caught']:.0%} | "
          f"escaped {result['escaped']:.0%} | "
          f"exhausted {result['exhausted']:.0%} | "
          f"loot {result['loot']:.2f} | steps {result['steps']:.0f} | "
          f"reward {result['reward']:+.1f}")


def main():
    random.seed(1)
    agent = SecurityAgent(epsilon_decay=0.998)   # explore slowly: many games
    weak, normal = security_training.GUARDS_WEAK, security_training.GUARDS_NORMAL
    mission, rand = security_training.THIEF_MISSION, security_training.THIEF_RANDOM

    print(f"BEFORE training: weak guards, mission thief, {TEST_GAMES} vaults "
          "the AI never trains on")
    show("security does nothing", security_training.evaluate(
        agent, TEST_GAMES, always_wait=True, guards=weak, thief=mission))
    show("untrained agent", security_training.evaluate(
        agent, TEST_GAMES, guards=weak, thief=mission))

    print("\nTraining (weak guards, mission thief):")
    for number in range(1, TRAIN_ROUNDS + 1):
        escaped = security_training.train(
            agent, GAMES_PER_ROUND, first_seed=(number - 1) * 100000,
            guards=weak, thief=mission)
        print(f"  round {number}: {GAMES_PER_ROUND} games, thief escaped "
              f"{escaped:.0%}, explore chance {agent.table.epsilon:.3f}")

    print("\nAFTER training")
    show("weak guards: trained", security_training.evaluate(
        agent, TEST_GAMES, guards=weak, thief=mission))
    show("normal guards: nothing", security_training.evaluate(
        agent, TEST_GAMES, always_wait=True, guards=normal, thief=mission))
    show("normal guards: trained", security_training.evaluate(
        agent, TEST_GAMES, guards=normal, thief=mission))
    show("random thief: nothing", security_training.evaluate(
        agent, TEST_GAMES, always_wait=True, guards=normal, thief=rand))
    show("random thief: trained", security_training.evaluate(
        agent, TEST_GAMES, guards=normal, thief=rand))

    print(f"\nThe notebook now has {len(agent.table.q)} situations.")


if __name__ == "__main__":
    main()
