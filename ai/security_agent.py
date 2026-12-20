"""
security_agent.py - The Security AI (Stage 4).

The agent is a thin wrapper around Sarah's QLearningTable (ai/q_learning.py,
used as it is, not changed).

    state   ->  from ai/security_state.py     (zone, alert, doors, loot)
    actions ->  WAIT, RAISE/LOWER ALERT, LOCK DOOR, SEND GUARD (environment/game.py)
    reward  ->  from ai/security_reward.py

Every game step the agent does two things:
    1. choose_action(state)  - look at the notebook and pick an action
    2. learn(...)            - after the step, fix the notebook with the reward
"""

from ai.q_learning import QLearningTable
from environment.game import (
    SECURITY_WAIT, SECURITY_RAISE_ALERT, SECURITY_LOWER_ALERT,
    SECURITY_LOCK_DOOR, SECURITY_SEND_GUARD,
)

SECURITY_ACTIONS = [SECURITY_WAIT, SECURITY_RAISE_ALERT, SECURITY_LOWER_ALERT,
                    SECURITY_LOCK_DOOR, SECURITY_SEND_GUARD]


class SecurityAgent:
    """Chooses an alert action each step and learns from the reward."""

    def __init__(self, alpha=0.1, gamma=0.95, epsilon=0.3,
                 epsilon_min=0.02, epsilon_decay=0.995):
        self.table = QLearningTable(
            SECURITY_ACTIONS, alpha=alpha, gamma=gamma, epsilon=epsilon,
            epsilon_min=epsilon_min, epsilon_decay=epsilon_decay)

    def choose_action(self, state, explore=True):
        """Pick an action. explore=False means "only use what you learned"."""
        return self.table.choose_action(state, explore=explore)

    def learn(self, state, action, reward, next_state, done):
        """Fix the score of 'action' in 'state' using the reward we got."""
        self.table.update(state, action, reward, next_state, done)

    def end_game(self):
        """Call after every game: explore a little less next time."""
        self.table.decay_epsilon()

    def save(self, path):
        self.table.save(path)

    def load(self, path):
        self.table.load(path)
