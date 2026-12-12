"""
route_follower.py - A thief that PLAYS the heist with one of our searches.

Planning a route is only half the job.  The other half is WALKING it inside
the real game, one move per turn, and noticing when the plan stops being
right.  That is what this file does: A* route execution and replanning.

How it plays, every turn
------------------------
    1. Look at the game state and work out the current objective, with the
       same rules as the rest of the game (environment/mission.py):
           Find the key -> Unlock the vault door -> Steal the loot -> Reach the EXIT
    2. Decide whether the current route is still good.  It plans a NEW route
       (runs BFS / DFS / Greedy / A*) only when it has to:
           * there is no route yet                  (first plan)
           * the objective changed                  (new objective)
           * a door changed since the route was made (map changed)
           * the next tile on the route is blocked  (route blocked)
           * the thief is not where the route says  (off route)
    3. Take ONE step along the route and report its numbers.

Planning only when needed is the point: a search costs time, so a good
planner reuses its route for as long as it is valid, and replans the moment
it is not.  With replan=False it never replans after a change (it only plans
for a new objective), which is the "without replanning" case of the
comparison in the proposal.

It is a controller
------------------
The game screens accept any object with choose_action(state), so this class
plugs straight into ai/controllers.py.  'stats' and describe() feed the
Algorithm Race panels (explored tiles, path length, cost, search time).

    thief = RouteFollower(astar)
    action = thief.choose_action(game.get_state())

It does not try to avoid guards or cameras: it is the CLASSICAL thief, the
baseline the learning thief is compared against.  A risk function can be
passed as extra_cost (for example Faiq's learned tile risk) to make it
prefer safer tiles.

It can also walk to a goal that SOMEONE ELSE chooses
----------------------------------------------------
Sarah's goal-choosing thief (ai/thief_goal_agent.py) uses its Q-table to
decide WHICH goal to go for (key, door, loot, exit, energy or wait), and
leaves the walking to a path-finder.  walk_to_goal() is that path-finder:

    walker = RouteFollower(astar)
    goal = ...                                   # chosen by the Q-table
    action = walker.walk_to_goal(state, "KEY")   # one step toward the key

goal_target() turns a goal into a tile.  When there are several (two loot
tiles, three energy cells) it picks the nearest by WALKING distance, using a
BFS distance map, not the straight-line guess.  available_goals(game), or
walker.possible_goals(state) from a state dictionary, lists the goals that
are possible right now, so the Q-table can skip the others.
"""

from types import SimpleNamespace

from algorithms import bfs
from algorithms.grid_graph import GridGraph
from algorithms.search_core import run_search
from environment.game import (
    ACTION_DOWN, ACTION_LEFT, ACTION_RIGHT, ACTION_UP, ACTION_WAIT,
)
from environment.mission import current_objective, objective_target
from environment.vault import ITEM_ENERGY, ITEM_GEM, ITEM_GOLD, ITEM_KEY, Vault

# Which action moves one tile in which direction
DIRECTIONS = {(0, -1): ACTION_UP, (0, 1): ACTION_DOWN,
              (-1, 0): ACTION_LEFT, (1, 0): ACTION_RIGHT}

# Why a new route was planned
FIRST_PLAN = "first plan"
NEW_OBJECTIVE = "new objective"
MAP_CHANGED = "map changed"
ROUTE_BLOCKED = "route blocked"
OFF_ROUTE = "off route"
REPLAN_REASONS = (MAP_CHANGED, ROUTE_BLOCKED, OFF_ROUTE)

# Goals another agent can ask for (upper case works too: "KEY", "DOOR", ...)
GOAL_KEY = "key"
GOAL_DOOR = "door"
GOAL_LOOT = "loot"
GOAL_EXIT = "exit"
GOAL_ENERGY = "energy"
GOAL_WAIT = "wait"
GOALS = (GOAL_KEY, GOAL_DOOR, GOAL_LOOT, GOAL_EXIT, GOAL_ENERGY, GOAL_WAIT)

ITEMS_FOR_GOAL = {GOAL_KEY: (ITEM_KEY,),
                  GOAL_LOOT: (ITEM_GOLD, ITEM_GEM),
                  GOAL_ENERGY: (ITEM_ENERGY,)}
GOAL_LABELS = {GOAL_KEY: "Get the key", GOAL_DOOR: "Unlock the vault door",
               GOAL_LOOT: "Steal the loot", GOAL_EXIT: "Reach the EXIT",
               GOAL_ENERGY: "Grab an energy cell", GOAL_WAIT: "Wait"}


def _goal_name(goal):
    name = str(goal).lower()
    if name not in GOALS:
        raise ValueError("Unknown goal " + repr(goal) + ". Use one of " + ", ".join(GOALS))
    return name


def goal_target(game, goal):
    """
    The tile to walk to for 'goal', or None if the goal is not possible now.

    game   anything with .thief and .vault: the real Game, or the view that
           RouteFollower builds from a state dictionary

    Not possible means: nothing of that kind is left, the thief cannot reach
    it yet (loot behind a locked door), the door goal without the key, or
    GOAL_WAIT, which has no tile at all.
    """
    goal = _goal_name(goal)
    vault, thief = game.vault, game.thief
    if goal == GOAL_WAIT:
        return None
    if goal == GOAL_EXIT:
        return vault.exit_pos
    if goal == GOAL_DOOR:
        if not thief.has_key:
            return None
        candidates = vault.locked_door_positions()
    else:
        kinds = ITEMS_FOR_GOAL[goal]
        candidates = [tile for tile, kind in vault.items.items() if kind in kinds]
    return nearest_by_walking(vault, thief.position, candidates)


def nearest_by_walking(vault, position, candidates):
    """
    The candidate with the fewest WALKING steps from 'position' (ties: the
    smaller tile), or None if none can be reached.

    One BFS distance map answers every item at once.  A locked door is not
    walkable, so each door gets its own map with just that door opened.
    """
    best = None
    plain = None
    for tile in sorted(candidates):
        if vault.is_locked_door(*tile):
            distances = bfs.distances_from(GridGraph(vault, open_doors=(tile,)), position)
        else:
            if plain is None:
                plain = bfs.distances_from(GridGraph(vault), position)
            distances = plain
        if tile in distances and (best is None or distances[tile] < best[0]):
            best = (distances[tile], tile)
    return None if best is None else best[1]


def available_goals(game):
    """The goals that are possible right now (GOAL_WAIT always is)."""
    return [goal for goal in GOALS
            if goal == GOAL_WAIT or goal_target(game, goal) is not None]


class RouteFollower:
    """Plans with one search algorithm and walks the plan, replanning when needed."""

    def __init__(self, algorithm, replan=True, extra_cost=None):
        """
        algorithm    one of the modules bfs, dfs, greedy, astar
        replan       False: never replan after a change (for comparisons)
        extra_cost   optional function tile -> extra cost, e.g. learned risk
        """
        self.algorithm = algorithm
        self.replan = replan
        self.extra_cost = extra_cost
        self.path = []               # the route: path[0] is where the thief stands
        self.target = None           # the tile the route leads to
        self.objective = ""
        self.planned_doors = None    # locked doors when the route was planned
        self.plans = 0               # searches run
        self.replans = 0             # searches caused by a change, not an objective
        self.reasons = []            # why each search was run, in order
        self.total_expanded = 0      # tiles expanded by all searches together
        self.total_ms = 0.0          # time spent searching
        self.last_result = None      # SearchResult of the latest search
        self._vault = None
        self._seed = None
        self.stats = {}

    # ------------------------------------------------------------------
    # The controller interface
    # ------------------------------------------------------------------
    def choose_action(self, state):
        """One step of the whole mission: key -> door -> loot -> exit."""
        game = self._game_view(state)
        self.objective = current_objective(game)
        target = objective_target(game)
        if target is None:
            self._update_stats("no objective left")
            return ACTION_WAIT
        return self._walk(game, target)

    def walk_to_goal(self, state, goal):
        """
        One step toward a goal chosen by someone else (e.g. the learning
        thief).  'goal' is one of GOALS; Sarah's upper-case GOAL_NAMES work
        too.  Returns ACTION_WAIT for GOAL_WAIT and for a goal that is not
        possible right now.
        """
        game = self._game_view(state)
        goal = _goal_name(goal)
        self.objective = GOAL_LABELS[goal]
        target = goal_target(game, goal)
        if target is None:
            self._update_stats("waiting" if goal == GOAL_WAIT else "goal not possible now")
            return ACTION_WAIT
        return self._walk(game, target)

    def possible_goals(self, state):
        """available_goals() from a state dictionary, so a Q-table can skip impossible goals."""
        return available_goals(self._game_view(state))

    def _walk(self, game, target):
        """Plan if needed, then take ONE step along the route to 'target'."""
        position = game.thief.position
        self._follow_progress(position)
        reason = self._reason_to_plan(game, position, target)
        if reason is not None:
            self._plan(game, position, target, reason)

        if len(self.path) < 2:
            self._update_stats("arrived" if position == target else "NO ROUTE")
            return ACTION_WAIT
        step = (self.path[1][0] - position[0], self.path[1][1] - position[1])
        self._update_stats()
        return DIRECTIONS.get(step, ACTION_WAIT)

    def describe(self):
        """Short lines for the decision panel."""
        remaining = max(0, len(self.path) - 1)
        return [
            "Planner: " + self.algorithm.NAME,
            "Objective: " + self.objective,
            "Route: " + str(remaining) + " steps left",
            "Plans: " + str(self.plans) + " (" + str(self.replans) + " replans)",
            "Explored so far: " + str(self.total_expanded) + " tiles",
        ]

    # ------------------------------------------------------------------
    # Deciding when to plan
    # ------------------------------------------------------------------
    def _follow_progress(self, position):
        """If the thief made the step the route expected, drop the old tile."""
        if len(self.path) >= 2 and self.path[1] == position:
            self.path.pop(0)

    def _reason_to_plan(self, game, position, target):
        if not self.path:
            return FIRST_PLAN if self.plans == 0 else NEW_OBJECTIVE
        if target != self.target:
            return NEW_OBJECTIVE
        if not self.replan:
            return None                          # follow the old route blindly
        if self._locked_doors(game) != self.planned_doors:
            return MAP_CHANGED
        if self.path[0] != position:
            return OFF_ROUTE
        if len(self.path) >= 2 and not self._can_enter(game, self.path[1], target):
            return ROUTE_BLOCKED
        return None

    def _can_enter(self, game, tile, target):
        vault = game.vault
        if vault.is_walkable(*tile):
            return True
        # The last step of an "unlock" route walks INTO the locked door.
        return tile == target and vault.is_locked_door(*tile) and game.thief.has_key

    # ------------------------------------------------------------------
    # Planning
    # ------------------------------------------------------------------
    def _plan(self, game, position, target, reason):
        # A locked door is only passable when it IS the goal (walking into
        # it with the key unlocks it).  Only that one door is opened, so the
        # route can never cut through a different locked door.
        opened = (target,) if game.vault.is_locked_door(*target) else ()
        graph = GridGraph(game.vault, open_doors=opened, extra_cost=self.extra_cost)
        result = run_search(self.algorithm.NAME,
                            self.algorithm.search(graph, position, target), graph)
        self.last_result = result
        self.path = list(result.path) if result.path else []
        self.target = target
        self.planned_doors = self._locked_doors(game)
        self.plans += 1
        if reason in REPLAN_REASONS:
            self.replans += 1
        self.reasons.append(reason)
        self.total_expanded += result.nodes_expanded
        self.total_ms += result.time_ms

    @staticmethod
    def _locked_doors(game):
        return frozenset(game.vault.locked_door_positions())

    # ------------------------------------------------------------------
    # Turning the state dictionary back into something the planner can use
    # ------------------------------------------------------------------
    def _game_view(self, state):
        """
        Controllers only receive game.get_state(), not the game.  The map is
        rebuilt once from the seed, then kept in step with the state: doors
        that are open in the game are opened here, and the items are copied.
        """
        seed = state.get("seed")
        still_locked = {tuple(door) for door in state["locked_doors"]}
        if self._vault is None or seed != self._seed or \
                not still_locked <= set(self._vault.locked_door_positions()):
            self._vault = Vault() if seed is None else Vault(seed=seed)
            self._seed = seed
        for door in self._vault.locked_door_positions():
            if door not in still_locked:
                self._vault.unlock_door(*door)
        items = state["items"]
        pairs = items.items() if isinstance(items, dict) else items
        self._vault.items = {tuple(tile): kind for tile, kind in pairs}

        thief = state["thief"]
        loot = int(thief["loot_count"])
        thief_view = SimpleNamespace(position=(thief["x"], thief["y"]),
                                     has_key=bool(thief["has_key"]),
                                     loot_count=loot, has_loot=loot > 0)
        return SimpleNamespace(thief=thief_view, vault=self._vault)

    # ------------------------------------------------------------------
    # Numbers for the Algorithm Race panel
    # ------------------------------------------------------------------
    def _update_stats(self, problem=None):
        """The race panel shows the objective itself, so 'status' only adds the plan counts."""
        result = self.last_result
        counts = str(self.plans) + " plans, " + str(self.replans) + " replans"
        self.stats = {
            "states": self.total_expanded,
            "time_ms": self.total_ms,
            "status": counts if problem is None else problem + " (" + counts + ")",
            "path": list(self.path),
            "plans": self.plans,
            "replans": self.replans,
        }
        if result is not None and result.found:
            self.stats["path_length"] = result.steps
            self.stats["path_cost"] = result.path_cost
