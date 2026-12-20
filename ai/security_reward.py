"""
security_reward.py - Points that tell the Security AI how well it is doing.

After every game tick we add up:

    + points when the thief is caught, or is worn out before escaping
    + a few points while the thief is in sight
    - points when the loot is stolen or the thief escapes
    - a small cost for every action other than WAIT
      (so security does not press buttons for no reason)
"""

from environment.game import (
    STATUS_CAUGHT, STATUS_WON, STATUS_EXHAUSTED,
    EVENT_LOOT_COLLECTED, SECURITY_WAIT,
)

REWARD_THIEF_CAUGHT = 100.0
REWARD_THIEF_EXHAUSTED = 100.0    # the thief ran out of energy: he never escaped, same as caught
REWARD_THIEF_IN_SIGHT = 1.0       # per tick, while a guard or camera sees the thief
PENALTY_LOOT_STOLEN = -10.0       # small: the thief needs loot to escape, so escaping is what really hurts
PENALTY_THIEF_ESCAPED = -100.0
PENALTY_ACTION = -0.2             # raising or lowering the alert is not free


def security_reward(game, info, security_action):
    """
    The reward for security after ONE tick.

    game              the Game, after game.step() was called
    info              the info dictionary that game.step() returned
    security_action   the action security chose for this tick
    """
    reward = 0.0

    if EVENT_LOOT_COLLECTED in info["events"]:
        reward += PENALTY_LOOT_STOLEN
    if game.seen_now:
        reward += REWARD_THIEF_IN_SIGHT
    if security_action not in (None, SECURITY_WAIT):
        reward += PENALTY_ACTION

    if game.status == STATUS_CAUGHT:
        reward += REWARD_THIEF_CAUGHT
    elif game.status == STATUS_EXHAUSTED:
        reward += REWARD_THIEF_EXHAUSTED
    elif game.status == STATUS_WON:
        reward += PENALTY_THIEF_ESCAPED
    return reward
