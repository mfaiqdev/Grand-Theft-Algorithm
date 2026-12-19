"""
train_security.py - Train the Security AI and save its notebook to a file.

Run:    python -m tools.train_security                 (about 8 minutes)
        python -m tools.train_security --seed 2 --out my_model.pkl

Training uses TRAIN vaults only, weak scripted guards and the mission thief.
Afterwards it checks the result on VALIDATION and TEST vaults (never trained
on) and compares it with security doing nothing.  The game loads the saved
file (ai/models/security_q.pkl) through ai/security_controller.py.
"""

import argparse
import os
import random

from ai.security_agent import SecurityAgent
from ai.security_controller import MODEL_PATH
from ai import security_training as training

ROUNDS = 4
GAMES_PER_ROUND = 500
CHECK_GAMES = 100


def show(title, result):
    print(f"  {title:<30} caught {result['caught']:.0%} | "
          f"escaped {result['escaped']:.0%} | exhausted {result['exhausted']:.0%} | "
          f"loot {result['loot']:.2f} | steps {result['steps']:.0f}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--out", default=MODEL_PATH)
    args = parser.parse_args()

    random.seed(args.seed)
    agent = SecurityAgent(epsilon_decay=0.998)
    weak, normal = training.GUARDS_WEAK, training.GUARDS_NORMAL
    mission = training.THIEF_MISSION

    for number in range(1, ROUNDS + 1):
        escaped = training.train(
            agent, GAMES_PER_ROUND, first_seed=(number - 1) * 100000,
            guards=weak, thief=mission)
        print(f"round {number}: {GAMES_PER_ROUND} games, thief escaped "
              f"{escaped:.0%}, explore chance {agent.table.epsilon:.3f}")

    for split in ("validation", "test"):
        print(f"\n{split} vaults (never trained on), normal guards, mission thief:")
        show("security does nothing", training.evaluate(
            agent, CHECK_GAMES, split=split, always_wait=True,
            guards=normal, thief=mission))
        show("trained security", training.evaluate(
            agent, CHECK_GAMES, split=split, guards=normal, thief=mission))

    folder = os.path.dirname(args.out)
    if folder:
        os.makedirs(folder, exist_ok=True)
    agent.save(args.out)
    print(f"\nSaved {len(agent.table.q)} situations to {args.out}")


if __name__ == "__main__":
    main()
