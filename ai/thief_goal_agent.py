"""
thief_goal_agent.py - Thief AI that learns WHICH GOAL to go for.

Old version: "at tile (2, 13), go RIGHT"  (only works on one fixed map)
New version: "I have no key, so go for the key"  (works on any map)

The Q-table picks the goal. A path-finder (A*) walks the route later.
"""

from ai.thief_agent import energy_level, guard_distance_level

# The goals the thief can choose from
GOAL_KEY = 0       # go and pick up the key
GOAL_DOOR = 1      # go to the locked vault door
GOAL_LOOT = 2      # go and steal loot
GOAL_EXIT = 3      # run to the exit
GOAL_ENERGY = 4    # go and grab an energy cell
GOAL_WAIT = 5      # stay still for a moment

ALL_GOALS = [GOAL_KEY, GOAL_DOOR, GOAL_LOOT, GOAL_EXIT, GOAL_ENERGY, GOAL_WAIT]
GOAL_NAMES = ["KEY", "DOOR", "LOOT", "EXIT", "ENERGY", "WAIT"]


def make_goal_state_key(state):
    """
    Shrink the game report into a short label WITHOUT any x or y.
    Because it has no map positions, it means the same on every map.
    """
    thief = state["thief"]
    return (
        thief["has_key"],                          # do I hold the key?
        len(state["locked_doors"]) == 0,           # is the door already open?
        thief["loot_count"] > 0,                   # am I carrying loot?
        energy_level(thief["energy"]),             # 0 low, 1 medium, 2 high
        state["alert_level"],                      # 0 calm, 1 suspicious, 2 alarm
        guard_distance_level(thief, state["guards"]),  # 0 near, 1 medium, 2 far
    )