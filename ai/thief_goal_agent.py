"""Goal-level Q-learning over feasible objectives with a weighted A* navigator."""

from collections import deque
import random
from ai.q_learning import QLearningTable
from ai.thief_agent import guard_distance_level
from algorithms import astar
from algorithms.grid_graph import GridGraph
from algorithms.search_core import manhattan, run_search
from environment.game import ACTION_WAIT, ACTION_VECTORS
from environment.security import (
    compute_visible_tiles,
    GUARD_VIEW_RANGE,
    CAMERA_VIEW_RANGE,
    GUARD_CHASE_INTERVAL,
    GUARD_ALERT_PATROL_INTERVAL,
    GUARD_PATROL_INTERVAL,
    build_route,
)
from environment.vault import Vault, ITEM_ENERGY, ITEM_GEM, ITEM_GOLD, ITEM_KEY

GOAL_NAMES = ["KEY", "DOOR", "LOOT", "EXIT", "ENERGY", "WAIT", "FLEE"]
ALL_GOALS = list(range(len(GOAL_NAMES)))
GOAL_KEY, GOAL_DOOR, GOAL_LOOT, GOAL_EXIT, GOAL_ENERGY, GOAL_WAIT, GOAL_FLEE = ALL_GOALS
MAX_GOAL_STEPS = 500
WAIT_GOAL_STEPS = 2
ACTIONS = {delta: action for action, delta in ACTION_VECTORS.items()}


def make_goal_state_key(state):
    t = state["thief"]
    # A second locked door may remain even after successfully spending the only key.
    spent = not t["has_key"] and ITEM_KEY not in state["items"].values()
    return (
        t["has_key"],
        spent,
        t["loot_count"] > 0,
        int(t["energy"] >= 30) + int(t["energy"] >= 65),
        state["alert_level"],
        guard_distance_level(t, state["guards"]),
        any(g["mode"] == "chase" for g in state["guards"]),
    )


def xy(actor):
    return actor["x"], actor["y"]


class ThiefGoalAgent:
    def __init__(
        self, alpha=0.12, gamma=0.98, epsilon=1.0, epsilon_min=0.05, epsilon_decay=0.995
    ):
        self.table = QLearningTable(
            ALL_GOALS, alpha, gamma, epsilon, epsilon_min, epsilon_decay
        )
        self.reset_episode()

    def attach(self, game):
        """Compatibility with earlier training scripts. Only observations are used."""

    def reset_episode(self):
        self.layout = None
        self.history = deque(maxlen=16)
        self.cooldown = 0
        self.goal = None
        self.stats = {}
        self._reset_goal()

    def _reset_goal(self):
        self.goal = None
        self.goal_steps = 0
        self.goal_reward = 0.0
        self.goal_key = None

    def _prepare(self, state):
        layout = state.get("seed"), frozenset(map(tuple, state["locked_doors"]))
        if layout == self.layout:
            return
        self.layout = layout
        self.vault = Vault(seed=layout[0])
        for p in self.vault.locked_door_positions():
            if p not in layout[1]:
                self.vault.unlock_door(*p)
        self.routes = [build_route(c) for c in self.vault.guard_routes]
        self.costs = {}
        self.graphs = {}
        self.distances = {}
        self.sight = {}

    def _graph(self, door=None):
        if door not in self.graphs:
            self.graphs[door] = GridGraph(
                self.vault,
                open_doors=() if door is None else (door,),
                extra_cost=lambda p: self.costs.get(p, 0.0),
            )
        return self.graphs[door]

    def _dist(self, target):
        """Reverse BFS, cached until the seed or door layout changes."""
        if target not in self.distances:
            g = self._graph(target if target in self.layout[1] else None)
            d = {target: 0}
            queue = deque([target])
            while queue:
                p = queue.popleft()
                for n in g.neighbours(p):
                    if n not in d:
                        d[n] = d[p] + 1
                        queue.append(n)
            self.distances[target] = d
        return self.distances[target]

    def goal_target(self, goal, state, view=None):
        self._prepare(state)
        pos = xy(state["thief"])
        if goal == GOAL_EXIT:
            return tuple(state["exit"])
        if goal == GOAL_DOOR:
            candidates = self.layout[1] if state["thief"]["has_key"] else ()
        else:
            kinds = {
                GOAL_KEY: (ITEM_KEY,),
                GOAL_ENERGY: (ITEM_ENERGY,),
                GOAL_LOOT: (ITEM_GOLD, ITEM_GEM),
            }.get(goal, ())
            candidates = [p for p, k in state["items"].items() if k in kinds]
        return min(
            ((self._dist(p)[pos], p) for p in candidates if pos in self._dist(p)),
            default=(0, None),
        )[1]

    def possible_goals(self, state, view=None):
        self._prepare(state)
        t = state["thief"]
        if t["loot_count"]:
            primary = GOAL_EXIT
        elif t["has_key"]:
            primary = GOAL_DOOR
        elif ITEM_KEY in state["items"].values():
            primary = GOAL_KEY
        else:
            primary = GOAL_LOOT
        goals = [primary] if self.goal_target(primary, state) is not None else []
        if t["energy"] < 65 and self.goal_target(GOAL_ENERGY, state) is not None:
            goals.append(GOAL_ENERGY)
        if not self.cooldown and guard_distance_level(t, state["guards"]) < 2:
            goals.extend((GOAL_FLEE, GOAL_WAIT))
        return goals or [GOAL_WAIT]

    def _visible(self, actor, radius):
        key = xy(actor), tuple(actor["facing"]), radius
        if key not in self.sight:
            self.sight[key] = compute_visible_tiles(self.vault, *key)
        return self.sight[key]

    def _danger(self, state, pos):
        # Estimate next patrol position. Chase targets are hidden, so reserve
        # one extra tile when the guard is due to move.
        risk = self.costs
        risk.clear()
        for p in self.history:
            risk[p] = risk.get(p, 0) + 1.6
        blocked = set()
        for c in state["cameras"]:
            for p in self._visible(c, CAMERA_VIEW_RANGE):
                risk[p] = risk.get(p, 0) + 1.5
        for i, g in enumerate(state["guards"]):
            guard = xy(g)
            if manhattan(guard, pos) > 13:
                continue
            patrol = g["mode"] == "patrol"
            interval = GUARD_CHASE_INTERVAL
            if patrol:
                interval = (
                    GUARD_ALERT_PATROL_INTERVAL
                    if state["alert_level"]
                    else GUARD_PATROL_INTERVAL
                )
            due = (state["tick"] + 1) % interval == 0
            prediction = guard
            if patrol and i < len(self.routes) and guard in self.routes[i]:
                route = self.routes[i]
                prediction = route[(route.index(guard) + 1) % len(route)]
            for p in self._visible(g, GUARD_VIEW_RANGE):
                risk[p] = risk.get(p, 0) + 2
            gx, gy = guard
            for dx in range(-4, 5):
                for dy in range(-4 + abs(dx), 5 - abs(dx)):
                    p = gx + dx, gy + dy
                    d = abs(dx) + abs(dy)
                    if d <= 1 or (
                        due and (manhattan(p, prediction) <= 1 if patrol else d <= 2)
                    ):
                        blocked.add(p)
                    risk[p] = risk.get(p, 0) + (90, 50, 7, 1.4, 0.3)[d]
        for p in blocked:
            risk[p] += 100
        return blocked

    def action_for_goal(self, goal, state):
        self._prepare(state)
        pos = xy(state["thief"])
        blocked = self._danger(state, pos)
        options = list(self._graph().neighbours(pos)) + [pos]
        safe = [p for p in options if p not in blocked]
        path = [pos]
        target = self.goal_target(goal, state)
        self.progress = 0
        if goal == GOAL_WAIT and pos not in blocked:
            move = pos
        elif target is not None:
            graph = self._graph(target if goal == GOAL_DOOR else None)
            result = run_search(astar.NAME, astar.search(graph, pos, target), graph)
            self.stats["states"] = self.stats.get("states", 0) + result.nodes_expanded
            self.stats["time_ms"] = self.stats.get("time_ms", 0) + result.time_ms
            self.stats["plans"] = self.stats.get("plans", 0) + 1
            path = result.path or [pos]
            move = path[1] if len(path) > 1 else pos
            # Unlocking consumes a tick and leaves the thief where it was.
            landing = pos if move in self.layout[1] else move
            dist = self._dist(target)
            if (
                landing in blocked
                and safe
                and not (goal == GOAL_EXIT and move == target)
            ):
                move = min(safe, key=lambda p: dist.get(p, 999) + self.costs.get(p, 0))
                path = [pos, move]
            self.progress = dist.get(pos, 0) - dist.get(move, 0)
        else:
            move = min(
                safe or options,
                key=lambda p: self.costs.get(p, 0) + (3 if p == pos else 0),
            )
            path = [pos, move]
        self.stats.update(
            path=path,
            path_length=len(path) - 1,
            path_cost=sum(1 + self.costs.get(p, 0) for p in path[1:]),
            status=GOAL_NAMES[goal],
        )
        return ACTIONS[move[0] - pos[0], move[1] - pos[1]]

    def choose_action(self, state, explore=True):
        if state["tick"] == 0:
            self.reset_episode()
        key = make_goal_state_key(state)
        if (
            self.goal is None
            or self.items != state["items"]
            or key != self.goal_key
            or self.goal_steps >= self.goal_limit
            or self.layout[1] != frozenset(state["locked_doors"])
        ):
            self._reset_goal()
            possible = self.possible_goals(state)
            row = self.table.q.get(key, {})
            if explore and random.random() < self.table.epsilon:
                self.goal = random.choice(possible)
            else:
                self.goal = max(possible, key=lambda g: row.get(g, 0.0))
            self.items = dict(state["items"])
            self.goal_key = key
            self.goal_limit = {GOAL_WAIT: WAIT_GOAL_STEPS, GOAL_FLEE: 3}.get(
                self.goal, MAX_GOAL_STEPS
            )
            if self.goal in (GOAL_WAIT, GOAL_FLEE):
                self.cooldown = 10
        self.goal_steps += 1
        self.cooldown = max(0, self.cooldown - 1)
        self.history.append(xy(state["thief"]))
        return self.action_for_goal(self.goal, state)

    def learn(self, state, action, reward, next_state, done):
        """Discount each tick and bootstrap once at the end of the chosen goal."""
        if self.goal is None:
            return
        shaped = reward + 0.32 * self.progress - (0.3 if action == ACTION_WAIT else 0)
        self.goal_reward += self.table.gamma ** (self.goal_steps - 1) * shaped
        key = make_goal_state_key(next_state)
        if (
            done
            or self.goal_steps >= self.goal_limit
            or key != self.goal_key
            or state["locked_doors"] != next_state["locked_doors"]
            or state["items"] != next_state["items"]
        ):
            future = 0.0
            if not done:
                values = self.table.q.get(key, {})
                future = max(
                    values.get(g, 0.0) for g in self.possible_goals(next_state)
                )
            row = self.table.q.setdefault(self.goal_key, dict.fromkeys(ALL_GOALS, 0.0))
            target = self.goal_reward + self.table.gamma**self.goal_steps * future
            row[self.goal] += self.table.alpha * (target - row[self.goal])
            self._reset_goal()

    def end_episode(self):
        self.table.decay_epsilon()
        self.reset_episode()

    def goal_name(self):
        return GOAL_NAMES[self.goal] if self.goal is not None else "NONE"

    def save(self, path):
        self.table.save(path)

    def load(self, path):
        self.table.load(path)

