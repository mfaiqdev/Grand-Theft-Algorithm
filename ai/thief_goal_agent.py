"""
thief_goal_agent.py - Thief AI that learns WHICH GOAL to go for.
The Q-table picks the goal. A* walks the route and looks out for guards.
"""

import copy
import random

from ai.q_learning import QLearningTable
from ai.thief_agent import energy_level, guard_distance_level
from algorithms import astar, bfs
from algorithms.grid_graph import GridGraph
from algorithms.route_follower import (
    RouteFollower, available_goals, goal_target as walker_goal_target,
)
from algorithms.search_core import run_search
from environment.game import (
    ACTION_WAIT, ACTION_UP, ACTION_DOWN, ACTION_LEFT, ACTION_RIGHT,
)
from environment.security import (
    compute_visible_tiles, GUARD_VIEW_RANGE, CAMERA_VIEW_RANGE,
)

GOAL_KEY = 0
GOAL_DOOR = 1
GOAL_LOOT = 2
GOAL_EXIT = 3
GOAL_ENERGY = 4
GOAL_WAIT = 5
GOAL_FLEE = 6      # run to a safe tile far from the guards and out of view

ALL_GOALS = [GOAL_KEY, GOAL_DOOR, GOAL_LOOT, GOAL_EXIT, GOAL_ENERGY, GOAL_WAIT,
             GOAL_FLEE]
GOAL_NAMES = ["KEY", "DOOR", "LOOT", "EXIT", "ENERGY", "WAIT", "FLEE"]

MAX_GOAL_STEPS = 500
WAIT_GOAL_STEPS = 10
INVALID_GOAL_PENALTY = -5.0

SAFETY_MARGIN = 2        # extra ticks of safety when comparing with a guard
DANGER_HORIZON = 10      # only look this many steps ahead for danger
CHASE_SPEED = 2.0        # a chasing guard moves one tile every 2 ticks
PATROL_SPEED = 3.0       # a patrolling guard moves one tile every 3 ticks
GUARD_CHECK_RANGE = 17   # guards farther than this cannot matter yet
FLEE_RANGE = 12
SAFE_ENOUGH = 14         # a tile this much safer than the guard is good enough
PATIENCE = 20            # after waiting this long, stop fearing far patrols
UNSAFE_TILE_COST = 60.0

_VECTOR_TO_ACTION = {
    (0, -1): ACTION_UP, (0, 1): ACTION_DOWN,
    (-1, 0): ACTION_LEFT, (1, 0): ACTION_RIGHT,
}


def make_goal_state_key(state):
    """Short label WITHOUT any x or y, so it means the same on every map."""
    thief = state["thief"]
    return (
        thief["has_key"],
        len(state["locked_doors"]) == 0,
        thief["loot_count"] > 0,
        energy_level(thief["energy"]),
        state["alert_level"],
        guard_distance_level(thief, state["guards"]),
    )


class ThiefGoalAgent:
    """Q-learning chooses the goal; A* walks the route and avoids guards."""

    def __init__(self, alpha=0.1, gamma=0.95, epsilon=1.0,
                 epsilon_min=0.05, epsilon_decay=0.995):
        self.table = QLearningTable(
            ALL_GOALS, alpha=alpha, gamma=gamma, epsilon=epsilon,
            epsilon_min=epsilon_min, epsilon_decay=epsilon_decay)
        self.walker = RouteFollower(astar)   # rebuilds the vault from state["seed"]
        self._graphs = {}                    # cached maps (building one is slow)
        self._waited = 0
        self._reset_goal()

    def attach(self, game):
        """Kept so old code still works. The agent now needs only the state."""

    def _reset_goal(self):
        self.goal = None
        self.goal_key = None
        self.goal_reward = 0.0
        self.goal_steps = 0
        self.goal_limit = MAX_GOAL_STEPS
        self._plan_status = "ok"     # "ok", "blocked" (no route) or "arrived"

    # ---------------- which goals make sense right now ----------------
    def _view(self, state):
        return self.walker._game_view(state)

    def _graph(self, view, opened=()):
        key = (self.walker._seed, frozenset(view.vault.locked_door_positions()), opened)
        graph = self._graphs.get(key)
        if graph is None:
            if len(self._graphs) > 300:
                self._graphs.clear()
            graph = GridGraph(view.vault, open_doors=opened)
            self._graphs[key] = graph
        return graph

    def possible_goals(self, state, view=None):
        """WAIT always; FLEE only when a guard exists; the rest when possible."""
        view = view or self._view(state)
        names = available_goals(view)
        goals = [g for g in ALL_GOALS[:GOAL_FLEE] if GOAL_NAMES[g].lower() in names]
        if state["guards"]:
            goals.append(GOAL_FLEE)
        return goals

    # ---------------- danger: which tiles can a guard reach first? ----------------
    def _guard_maps(self, plain, pos, state):
        impatient = self._waited > PATIENCE
        maps = []
        for g in state["guards"]:
            if abs(g["x"] - pos[0]) + abs(g["y"] - pos[1]) > GUARD_CHECK_RANGE:
                continue
            chasing = g["mode"] in ("chase", "return")
            speed = CHASE_SPEED if chasing else PATROL_SPEED
            horizon = DANGER_HORIZON if (chasing or not impatient) else 3
            maps.append((speed, horizon, bfs.distances_from(plain, (g["x"], g["y"]))))
        return maps

    @staticmethod
    def _is_unsafe(maps, tile, steps):
        for speed, horizon, dist in maps:
            if tile in dist and steps <= horizon and steps + SAFETY_MARGIN >= speed * dist[tile]:
                return True
        return False

    def _flee_target(self, view, state, td, maps):
        """The closest tile that is safe enough and out of view (else the safest)."""
        if not maps:
            return None
        seen = set()
        for c in state["cameras"]:
            seen |= compute_visible_tiles(view.vault, (c["x"], c["y"]),
                                          tuple(c["facing"]), CAMERA_VIEW_RANGE)
        for g in state["guards"]:
            seen |= compute_visible_tiles(view.vault, (g["x"], g["y"]),
                                          tuple(g["facing"]), GUARD_VIEW_RANGE)
        best, best_score = None, None
        near, near_steps = None, None
        for tile, steps in td.items():
            if steps > FLEE_RANGE:
                continue
            reach = min((speed * dist[tile] for speed, _h, dist in maps if tile in dist),
                        default=999.0)
            margin = reach - steps
            score = margin - (20 if tile in seen else 0)
            if best_score is None or score > best_score:
                best, best_score = tile, score
            if tile not in seen and margin >= SAFE_ENOUGH and \
                    (near_steps is None or steps < near_steps):
                near, near_steps = tile, steps
        return near if near is not None else best

    # ---------------- goal -> next action ----------------
    def goal_target(self, goal, state, view=None):
        if goal in (GOAL_WAIT, GOAL_FLEE):
            return None
        return walker_goal_target(view or self._view(state), GOAL_NAMES[goal].lower())

    def action_for_goal(self, goal, state):
        """Next action (0-4) for the goal. Sets self._plan_status."""
        self._plan_status = "ok"
        if goal == GOAL_WAIT:
            return ACTION_WAIT

        view = self._view(state)
        vault = view.vault
        pos = view.thief.position
        plain = self._graph(view)
        td = bfs.distances_from(plain, pos)
        maps = self._guard_maps(plain, pos, state)

        def unsafe_cost(tile):
            return UNSAFE_TILE_COST if self._is_unsafe(maps, tile, td.get(tile, 99)) else 0.0

        def route(target):
            opened = (target,) if vault.is_locked_door(*target) else ()
            graph = copy.copy(self._graph(view, opened))   # shares the map, own costs
            graph._extra_cost = unsafe_cost
            return run_search(astar.NAME, astar.search(graph, pos, target), graph).path

        def first_step(path):
            step = (path[1][0] - pos[0], path[1][1] - pos[1])
            return _VECTOR_TO_ACTION.get(step, ACTION_WAIT)

        if goal == GOAL_FLEE:
            target = self._flee_target(view, state, td, maps)
            if target is None:
                self._plan_status = "blocked"
                return ACTION_WAIT
            if target == pos:
                self._plan_status = "arrived"
                return ACTION_WAIT
            path = route(target)
            return first_step(path) if path and len(path) >= 2 else ACTION_WAIT

        target = self.goal_target(goal, state, view)
        if target is None:
            self._plan_status = "blocked"
            return ACTION_WAIT
        if target == pos:
            self._plan_status = "arrived"
            return ACTION_WAIT
        path = route(target)
        if not path or len(path) < 2:
            self._plan_status = "blocked"
            return ACTION_WAIT
        if all(not self._is_unsafe(maps, tile, i)
               for i, tile in enumerate(path) if i > 0):
            return first_step(path)

        # The way is not safe: run to a safer tile instead of walking into a guard.
        flee = self._flee_target(view, state, td, maps)
        if flee is None or flee == pos:
            return ACTION_WAIT
        flee_path = route(flee)
        return first_step(flee_path) if flee_path and len(flee_path) >= 2 else ACTION_WAIT

    # ---------------- the agent interface ----------------
    def _pick_goal(self, key, possible, explore):
        if explore and random.random() < self.table.epsilon:
            return random.choice(possible)
        best = max(self.table.get_q(key, g) for g in possible)
        return random.choice([g for g in possible if self.table.get_q(key, g) == best])

    def choose_action(self, state, explore=True):
        key = make_goal_state_key(state)
        if (self.goal is None or key != self.goal_key
                or self.goal_steps >= self.goal_limit):
            self._reset_goal()
            self.goal = self._pick_goal(key, self.possible_goals(state), explore)
            self.goal_key = key
            self.goal_limit = WAIT_GOAL_STEPS if self.goal == GOAL_WAIT else MAX_GOAL_STEPS
        self.goal_steps += 1
        action = self.action_for_goal(self.goal, state)
        self._waited = self._waited + 1 if action == ACTION_WAIT else 0

        # A goal that cannot be done, or is already reached, ends right now.
        if self.goal != GOAL_WAIT and action == ACTION_WAIT \
                and self._plan_status in ("blocked", "arrived"):
            if explore:
                if self._plan_status == "blocked":
                    self._update(self.goal_key, self.goal, INVALID_GOAL_PENALTY, state, True)
                else:
                    self._update(self.goal_key, self.goal, self.goal_reward, state, False)
            self._reset_goal()
        return action

    def _update(self, key, goal, reward, next_state, done):
        """Q update that only looks at goals possible in the next state."""
        row = self.table._row(key)
        future = 0.0
        if not done:
            next_key = make_goal_state_key(next_state)
            future = max(self.table.get_q(next_key, g)
                         for g in self.possible_goals(next_state))
        target = reward + self.table.gamma * future
        row[goal] += self.table.alpha * (target - row[goal])

    def learn(self, state, action, reward, next_state, done):
        """Learn once per GOAL: add up rewards, update when the situation changes."""
        if self.goal is None:
            return
        self.goal_reward += reward
        next_key = make_goal_state_key(next_state)
        if done or next_key != self.goal_key or self.goal_steps >= self.goal_limit:
            self._update(self.goal_key, self.goal, self.goal_reward, next_state, done)
            self._reset_goal()

    def end_episode(self):
        self.table.decay_epsilon()
        self._reset_goal()
        self._waited = 0

    def goal_name(self):
        return GOAL_NAMES[self.goal] if self.goal is not None else "NONE"

    def save(self, path):
        self.table.save(path)

    def load(self, path):
        self.table.load(path)