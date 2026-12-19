"""
thief_goal_agent.py - Thief AI that learns WHICH GOAL to go for.

Old version: "at tile (2, 13), go RIGHT"  (only works on one fixed map)
New version: "I have no key, so go for the key"  (works on any map)

The Q-table picks the goal. A path-finder (A*) walks the route later.
"""

from ai.q_learning import QLearningTable
from ai.thief_agent import energy_level, guard_distance_level
from algorithms.astar import find_path
from environment.game import (
    ACTION_WAIT, ACTION_UP, ACTION_DOWN, ACTION_LEFT, ACTION_RIGHT,
)
from environment.vault import ITEM_KEY, ITEM_GOLD, ITEM_GEM, ITEM_ENERGY

# The goals the thief can choose from
GOAL_KEY = 0       # go and pick up the key
GOAL_DOOR = 1      # go to the locked vault door
GOAL_LOOT = 2      # go and steal loot
GOAL_EXIT = 3      # run to the exit
GOAL_ENERGY = 4    # go and grab an energy cell
GOAL_WAIT = 5      # stay still for a moment

ALL_GOALS = [GOAL_KEY, GOAL_DOOR, GOAL_LOOT, GOAL_EXIT, GOAL_ENERGY, GOAL_WAIT]
GOAL_NAMES = ["KEY", "DOOR", "LOOT", "EXIT", "ENERGY", "WAIT"]

MAX_GOAL_STEPS = 60    # re-pick a goal after this many steps, even if nothing changed

# Turn a one-tile move (dx, dy) back into an action number
_VECTOR_TO_ACTION = {
    (0, -1): ACTION_UP, (0, 1): ACTION_DOWN,
    (-1, 0): ACTION_LEFT, (1, 0): ACTION_RIGHT,
}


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


class ThiefGoalAgent:
    """Q-learning chooses the goal; A* walks the route to it."""

    def __init__(self, alpha=0.1, gamma=0.95, epsilon=1.0,
                 epsilon_min=0.05, epsilon_decay=0.995):
        self.table = QLearningTable(
            ALL_GOALS, alpha=alpha, gamma=gamma, epsilon=epsilon,
            epsilon_min=epsilon_min, epsilon_decay=epsilon_decay)
        self.game = None          # set with attach(); A* needs the vault walls
        self._reset_goal()

    # ------------------------------------------------------------------
    # Setup
    # ------------------------------------------------------------------
    def attach(self, game):
        """
        Give the agent the Game so it can read game.vault (the walls).
        get_state() has no wall layout, but A* needs one. We read game.vault
        at call time because reset() builds a new Vault each episode.
        """
        self.game = game

    def _reset_goal(self):
        self.goal = None          # the goal we are committed to
        self.goal_key = None      # state key when the goal was chosen
        self.goal_reward = 0.0    # reward collected while pursuing it
        self.goal_steps = 0
        self._path = None         # cached A* route
        self._path_target = None

    # ------------------------------------------------------------------
    # Goal -> target tile
    # ------------------------------------------------------------------
    @staticmethod
    def _nearest(thief, tiles):
        """The tile closest (Manhattan) to the thief, or None."""
        tiles = [tuple(t) for t in tiles]
        if not tiles:
            return None
        return min(tiles, key=lambda t: abs(t[0] - thief["x"]) + abs(t[1] - thief["y"]))

    def goal_target(self, goal, state):
        """Map a goal to an (x, y) tile, or None if the map has no such thing."""
        thief = state["thief"]
        items = state["items"]    # assumed {(x, y): ITEM_*}
        if goal == GOAL_KEY:
            return self._nearest(thief, [p for p, i in items.items() if i == ITEM_KEY])
        if goal == GOAL_DOOR:
            return self._nearest(thief, state["locked_doors"])
        if goal == GOAL_LOOT:
            return self._nearest(thief, [p for p, i in items.items()
                                         if i in (ITEM_GOLD, ITEM_GEM)])
        if goal == GOAL_EXIT:
            return tuple(state["exit"])
        if goal == GOAL_ENERGY:
            return self._nearest(thief, [p for p, i in items.items() if i == ITEM_ENERGY])
        return None               # GOAL_WAIT

    # ------------------------------------------------------------------
    # Goal -> next action (A*)
    # ------------------------------------------------------------------
    def action_for_goal(self, goal, state):
        """Next action (0-4) on the A* route to the goal. WAIT if there is none."""
        target = self.goal_target(goal, state)
        if target is None:
            return ACTION_WAIT
        pos = (state["thief"]["x"], state["thief"]["y"])
        if pos == target:
            return ACTION_WAIT

        # Reuse the cached route while we are still on it
        if self._path is None or self._path_target != target or pos not in self._path:
            # Walking INTO the locked door is how the thief unlocks it
            through = (goal == GOAL_DOOR and state["thief"]["has_key"])
            self._path = find_path(self.game.vault, pos, target,
                                   through_locked_doors=through)
            self._path_target = target
        if not self._path or pos not in self._path:
            self._path = None
            return ACTION_WAIT    # unreachable (e.g. loot behind a locked door)

        i = self._path.index(pos)
        if i + 1 >= len(self._path):
            return ACTION_WAIT
        nx, ny = self._path[i + 1]
        return _VECTOR_TO_ACTION.get((nx - pos[0], ny - pos[1]), ACTION_WAIT)

    # ------------------------------------------------------------------
    # The agent interface (same shape as ThiefAgent)
    # ------------------------------------------------------------------
    def choose_action(self, state, explore=True):
        """Keep the current goal until the situation changes, then walk to it."""
        key = make_goal_state_key(state)
        if (self.goal is None or key != self.goal_key
                or self.goal_steps >= MAX_GOAL_STEPS):
            self._reset_goal()
            self.goal = self.table.choose_action(key, explore=explore)
            self.goal_key = key
        self.goal_steps += 1
        return self.action_for_goal(self.goal, state)

    def learn(self, state, action, reward, next_state, done):
        """
        Learn once per GOAL, not once per step: add up the rewards while
        chasing the goal, then update the table when the situation changes.
        """
        if self.goal is None:
            return
        self.goal_reward += reward
        next_key = make_goal_state_key(next_state)
        if done or next_key != self.goal_key or self.goal_steps >= MAX_GOAL_STEPS:
            self.table.update(self.goal_key, self.goal, self.goal_reward,
                              next_key, done)
            self._reset_goal()

    def end_episode(self):
        """Call after every finished game: explore a little less."""
        self.table.decay_epsilon()
        self._reset_goal()

    def goal_name(self):
        return GOAL_NAMES[self.goal] if self.goal is not None else "NONE"

    def save(self, path):
        self.table.save(path)

    def load(self, path):
        self.table.load(path)
