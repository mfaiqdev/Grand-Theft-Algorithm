"""
trap_detector.py - "Can the thief still win from here?"

What is a trap?
---------------
A TRAP is a move after which the heist can no longer be completed, whatever
the thief does next.  In Counterplay that happens because of ENERGY: every
step costs energy, and at 0 the thief collapses.  Wandering too far from the
remaining objectives can make the rest of the heist impossible, long before
anything looks wrong on screen.  (Guards are not part of this check: it is
about the map, the items and the energy.)

How it decides: depth-first search over PLANS, with backtracking
----------------------------------------------------------------
To win, the thief still has to do some of these, in this order:

    get the key  ->  unlock the vault door  ->  pick up loot  ->  reach the exit

and it may detour to any energy cell that is still lying around.

The detector runs a DFS over these choices:
    * from the current situation, try each possible next objective
      (or an energy-cell detour);
    * if there is enough energy to walk there, go DEEPER from that new
      situation;
    * if a choice leads nowhere, BACKTRACK and try the next one;
    * the moment one complete plan reaches the exit with loot: not a trap.
If every branch fails, the situation is a trap.  Failed situations are
remembered (memoization), so no situation is explored twice.

Walking distances come from BFS distance maps (bfs.distances_from).  Each
map is computed once, the first time it is needed, so every step of the DFS
is just a dictionary lookup.

Following the game's rules exactly
----------------------------------
* A step costs MOVE_ENERGY_COST, or CARRYING_ENERGY_COST once loot is carried.
* Bumping a locked door costs WAIT_ENERGY_COST; with the key it unlocks the
  door and uses the key up.  The thief stays where it is.
* Energy must stay above 0 after every step, EXCEPT the step onto the exit
  with loot (the game checks for a win before it checks for exhaustion) and
  the step onto an energy cell (the cell refills before the check).
* Simplification: items crossed by accident between two objectives are not
  counted.  On our level that can only mean an extra energy cell is missed,
  so the detector errs on the side of caution.

Using it
--------
    detector = TrapDetector(vault)
    detector.can_finish(position, energy, has_key, loot_count)   -> True / False
    detector.find_plan(position, energy, has_key, loot_count)    -> list of PlanStep, or None
    detector.check_moves(position, energy, has_key, loot_count)  -> {"UP": "safe", ...}
    detector.trap_tiles(energy, reachable_from=position)         -> set of tiles

The thief AI can use check_moves() to never choose a move that makes winning
impossible.  GlassBrain draws trap_tiles() on the map.

Build a NEW TrapDetector when the map itself changes (a door is locked or
unlocked by someone other than the thief).  Picked-up items do not need a new
detector: pass the remaining items in 'items'.

From the game (the easy way)
----------------------------
GameTrapDetector works straight from game.get_state(), the same dictionary
every AI controller receives, so teammates never have to build anything:

    traps = GameTrapDetector()          # create ONE and keep it
    traps.check(state)                  -> {"WAIT": "safe", "UP": "trap", ...}
    traps.safe_actions(state)           -> action numbers that are not traps
    traps.report(state)                 -> TrapReport with text for a panel
"""

from dataclasses import dataclass, field

from algorithms.bfs import distances_from
from algorithms.grid_graph import GridGraph
from environment.game import (
    ACTION_NAMES, ACTION_VECTORS, ACTION_WAIT,
    CARRYING_ENERGY_COST, ENERGY_CELL_AMOUNT, MOVE_ENERGY_COST,
    REQUIRED_LOOT, WAIT_ENERGY_COST,
)
from environment.player import MAX_ENERGY
from environment.vault import ITEM_ENERGY, ITEM_GEM, ITEM_GOLD, ITEM_KEY, Vault

LOOT_KINDS = (ITEM_GOLD, ITEM_GEM)
EPSILON = 1e-9                      # protects against tiny floating-point errors

# What check_moves() can say about a move
SAFE = "safe"          # the heist can still be completed after this move
TRAP = "trap"          # after this move the heist can no longer be completed
BLOCKED = "blocked"    # a wall or a locked door without the key: you do not move
WIN = "win"            # this move wins the game


@dataclass(frozen=True)
class PlanStep:
    """One step of a plan the detector found."""
    action: str            # "key", "unlock", "loot", "energy" or "exit"
    target: tuple          # the tile to walk to (for "unlock": the door)
    steps: int             # how many moves it takes to get there
    energy_left: float     # energy after this step of the plan


class TrapDetector:
    """Answers 'can the thief still win from here?' for one version of the map."""

    def __init__(self, vault):
        self.exit = vault.exit_pos
        self.items = dict(vault.items)                       # tile -> kind
        self.locked_doors = tuple(vault.locked_door_positions())
        self._vault = vault
        self._distance_maps = {}                             # (opened door, target) -> map
        # Snapshot the map NOW (closed doors, and each door opened on its own),
        # so later changes to the vault cannot confuse this detector.
        self._graphs = {None: GridGraph(vault)}              # opened door -> GridGraph
        for door in self.locked_doors:
            self._graphs[door] = GridGraph(vault, open_doors=(door,))

    # ------------------------------------------------------------------
    # Public questions
    # ------------------------------------------------------------------
    def can_finish(self, position, energy, has_key=False, loot_count=0,
                   items=None, opened_door=None):
        """True if at least one plan still wins from this situation."""
        return self.find_plan(position, energy, has_key, loot_count,
                              items, opened_door) is not None

    def find_plan(self, position, energy, has_key=False, loot_count=0,
                  items=None, opened_door=None):
        """
        A winning plan from this situation, as a list of PlanStep, or None.

        items        the items still on the map (tile -> kind); default: all
                     items that were there when the detector was built
        opened_door  a door from vault.locked_door_positions() that the thief
                     has unlocked since then
        """
        remaining = frozenset((self.items if items is None else items).items())
        return self._plan(position, energy, has_key, opened_door, loot_count,
                          remaining, failed=set())

    def check_moves(self, position, energy, has_key=False, loot_count=0,
                    items=None, opened_door=None):
        """
        Judge all five actions the thief can take right now.

        Returns a dictionary action name -> SAFE, TRAP, BLOCKED or WIN,
        for example {"WAIT": "safe", "UP": "trap", "DOWN": "blocked", ...}.
        """
        items = dict(self.items if items is None else items)
        verdicts = {}
        for action, (dx, dy) in ACTION_VECTORS.items():
            name = ACTION_NAMES[action]
            target = (position[0] + dx, position[1] + dy)

            if action == ACTION_WAIT:
                after = self._situation(position, energy - WAIT_ENERGY_COST,
                                        has_key, loot_count, items, opened_door)
            elif self._is_locked(target, opened_door):
                if not has_key:
                    verdicts[name] = BLOCKED
                    continue
                # Bumping the door with the key unlocks it; the thief stays put.
                after = self._situation(position, energy - WAIT_ENERGY_COST,
                                        False, loot_count, items, target)
            elif target not in self._graph(opened_door):
                verdicts[name] = BLOCKED
                continue
            else:
                after = self._arrive(target, energy, has_key, loot_count, items, opened_door)
                if after is WIN:
                    verdicts[name] = WIN
                    continue

            verdicts[name] = SAFE if after is not None and self.can_finish(**after) else TRAP
        return verdicts

    def trap_tiles(self, energy, has_key=False, loot_count=0, items=None,
                   opened_door=None, reachable_from=None):
        """
        Every walkable tile where, if the thief stood there with this much
        energy (and this inventory), the heist could no longer be completed.
        Standing on an item tile counts as picking the item up.

        reachable_from   only look at tiles the thief could actually walk to
                         from this tile (for example its current position);
                         otherwise places it cannot even get to, like the
                         inside of the still-locked vault, count as traps.
        """
        items = dict(self.items if items is None else items)
        graph = self._graph(opened_door)
        tiles = graph.nodes if reachable_from is None else distances_from(graph, reachable_from)
        traps = set()
        for tile in tiles:
            here = self._situation(tile, energy, has_key, loot_count, dict(items), opened_door)
            item = items.get(tile)
            if item is not None:
                # Apply the item as if the thief had just walked onto it.
                here = self._pick_up(tile, item, energy, has_key, loot_count, items, opened_door)
            if here is WIN:
                continue
            if here is None or not self.can_finish(**here):
                traps.add(tile)
        return traps

    # ------------------------------------------------------------------
    # The depth-first search over plans
    # ------------------------------------------------------------------
    def _plan(self, position, energy, has_key, opened, loot_count, items, failed):
        memo_key = (position, round(energy, 4), has_key, opened, loot_count, items)
        if memo_key in failed:
            return None                       # we already know this one is hopeless

        cost = CARRYING_ENERGY_COST if loot_count > 0 else MOVE_ENERGY_COST
        loot_needed = max(0, REQUIRED_LOOT - loot_count)

        # 1. Enough loot already?  Try to walk straight out.
        if loot_needed == 0:
            steps = self._steps(opened, position, self.exit)
            if steps is not None:
                left = self._walk(energy, steps, cost, last_step_may_empty=True)
                if left is not None:
                    return [PlanStep("exit", self.exit, steps, left)]

        # 2. Collect the possible next moves of the plan.
        options = []                          # (order, PlanStep, next situation)
        for tile, kind in items:
            steps = self._steps(opened, position, tile)
            if steps is None:
                continue
            rest = items - {(tile, kind)}
            if kind in LOOT_KINDS and loot_needed > 0:
                left = self._walk(energy, steps, cost)
                if left is not None:
                    options.append((0, steps, PlanStep("loot", tile, steps, left),
                                    (tile, left, has_key, opened, loot_count + 1, rest)))
            elif kind == ITEM_KEY and not has_key and opened is None and self.locked_doors:
                left = self._walk(energy, steps, cost)
                if left is not None:
                    options.append((1, steps, PlanStep("key", tile, steps, left),
                                    (tile, left, True, opened, loot_count, rest)))
            elif kind == ITEM_ENERGY:
                left = self._walk(energy, steps, cost, last_step_may_empty=True)
                if left is not None:
                    left = min(MAX_ENERGY, left + ENERGY_CELL_AMOUNT)
                    options.append((3, steps, PlanStep("energy", tile, steps, left),
                                    (tile, left, has_key, opened, loot_count, rest)))

        if has_key and opened is None:
            for door in self.locked_doors:
                for stand in self._door_sides(door):
                    steps = self._steps(None, position, stand)
                    if steps is None:
                        continue
                    left = self._walk(energy, steps, cost)
                    if left is not None and left - WAIT_ENERGY_COST > EPSILON:
                        left -= WAIT_ENERGY_COST
                        options.append((2, steps, PlanStep("unlock", door, steps, left),
                                        (stand, left, False, door, loot_count, items)))

        # 3. Depth first: try the most useful, closest options first, and
        #    backtrack to the next option whenever one fails.
        options.sort(key=lambda option: (option[0], option[1]))
        for _order, _steps, step, situation in options:
            rest_of_plan = self._plan(*situation, failed)
            if rest_of_plan is not None:
                return [step] + rest_of_plan

        failed.add(memo_key)
        return None

    @staticmethod
    def _walk(energy, steps, cost, last_step_may_empty=False):
        """
        Energy left after walking 'steps' steps, or None if the thief would
        collapse on the way.  If last_step_may_empty is True (stepping onto
        the exit or an energy cell), the very last step may use up the last
        energy without losing.
        """
        if steps == 0:
            return energy
        before_last = energy - (steps - 1) * cost
        if before_last <= EPSILON:
            return None
        after = max(0.0, before_last - cost)
        if after <= EPSILON and not last_step_may_empty:
            return None
        return after

    # ------------------------------------------------------------------
    # Simulating one move with the game's rules
    # ------------------------------------------------------------------
    def _arrive(self, tile, energy, has_key, loot_count, items, opened):
        """Step onto a walkable tile, paying energy and picking up its item."""
        cost = CARRYING_ENERGY_COST if loot_count > 0 else MOVE_ENERGY_COST
        energy = max(0.0, energy - cost)
        item = items.get(tile)
        if item is not None:
            return self._pick_up(tile, item, energy, has_key, loot_count, items, opened)
        if tile == self.exit and loot_count >= REQUIRED_LOOT:
            return WIN
        return self._situation(tile, energy, has_key, loot_count, items, opened)

    def _pick_up(self, tile, item, energy, has_key, loot_count, items, opened):
        rest = {t: k for t, k in items.items() if t != tile}
        if item == ITEM_KEY:
            has_key = True
        elif item in LOOT_KINDS:
            loot_count += 1
        elif item == ITEM_ENERGY:
            energy = min(MAX_ENERGY, energy + ENERGY_CELL_AMOUNT)
        if tile == self.exit and loot_count >= REQUIRED_LOOT:
            return WIN
        return self._situation(tile, energy, has_key, loot_count, rest, opened)

    @staticmethod
    def _situation(position, energy, has_key, loot_count, items, opened):
        """The keyword arguments for can_finish(), or None if out of energy."""
        if energy <= EPSILON:
            return None
        return {"position": position, "energy": energy, "has_key": has_key,
                "loot_count": loot_count, "items": items, "opened_door": opened}

    # ------------------------------------------------------------------
    # Graphs and distances (built lazily and cached)
    # ------------------------------------------------------------------
    def _graph(self, opened):
        return self._graphs[opened]

    def _steps(self, opened, start, target):
        """Fewest steps from start to target, or None if unreachable."""
        key = (opened, target)
        if key not in self._distance_maps:
            self._distance_maps[key] = distances_from(self._graph(opened), target)
        return self._distance_maps[key].get(start)

    def _door_sides(self, door):
        """Walkable tiles next to a locked door: where the thief stands to unlock it."""
        return [tile for tile in self._graph(door).neighbours(door)
                if tile in self._graph(None)]

    def _is_locked(self, tile, opened):
        return tile in self.locked_doors and tile != opened


# ---------------------------------------------------------------------------
# Using the Trap Detector from the game
# ---------------------------------------------------------------------------
@dataclass
class TrapReport:
    """Everything the Trap Detector panel needs to show, as plain data."""
    winnable: bool                         # can the heist still be won from here?
    verdicts: dict                         # action name -> SAFE / TRAP / BLOCKED / WIN
    plan: list | None                      # one winning plan (PlanStep list), or None
    lines: list = field(default_factory=list)    # short text lines for a panel

    @property
    def trap_moves(self):
        """Names of the moves that would make the heist impossible."""
        return [name for name, verdict in self.verdicts.items() if verdict == TRAP]


def _pairs(items):
    """state["items"] is a dict {tile: kind}; accept a list of (tile, kind) too."""
    return items.items() if isinstance(items, dict) else items


def _vault_for_seed(seed):
    return Vault() if seed is None else Vault(seed=seed)


class GameTrapDetector:
    """
    The Trap Detector for game states.  Create ONE and reuse it: it keeps one
    TrapDetector per vault, so the map and the BFS distance maps are built
    only once per vault, not on every move.

    'state' is the dictionary from game.get_state().  The vault is rebuilt
    from state["seed"] (None = the demo vault), and the doors and items that
    are still there come from the state itself.
    """

    def __init__(self):
        self._detectors = {}               # seed -> TrapDetector of the untouched vault
        self._last_report = (None, None)   # (situation, TrapReport) for repeated calls

    # ---------------- questions ----------------
    def check(self, state):
        """Verdict for each of the five moves: {"UP": "safe", "DOWN": "trap", ...}."""
        detector, situation = self._situation(state)
        return detector.check_moves(**situation)

    def can_finish(self, state):
        """True if the heist can still be won from this state."""
        detector, situation = self._situation(state)
        return detector.can_finish(**situation)

    def safe_actions(self, state):
        """
        Action numbers (0 WAIT ... 4 RIGHT) that keep the heist winnable.

        For a thief AI: choose only among these.  If the heist is already
        lost, nothing is safe, so every move that is not blocked is returned
        and the AI can carry on normally.
        """
        verdicts = self.check(state)
        good = [action for action in ACTION_VECTORS
                if verdicts[ACTION_NAMES[action]] in (SAFE, WIN)]
        if good:
            return good
        return [action for action in ACTION_VECTORS
                if verdicts[ACTION_NAMES[action]] != BLOCKED]

    def report(self, state):
        """A TrapReport for the current state, with text lines for a panel."""
        detector, situation = self._situation(state)
        key = (situation["position"], round(situation["energy"], 4), situation["has_key"],
               situation["loot_count"], frozenset(situation["items"].items()),
               situation["opened_door"], state.get("seed"))
        if self._last_report[0] == key:
            return self._last_report[1]
        verdicts = detector.check_moves(**situation)
        plan = detector.find_plan(**situation)
        report = TrapReport(plan is not None, verdicts, plan,
                            _report_lines(plan, verdicts, situation["energy"]))
        self._last_report = (key, report)
        return report

    # ---------------- turning a state into a situation ----------------
    def detector_for(self, seed):
        if seed not in self._detectors:
            self._detectors[seed] = TrapDetector(_vault_for_seed(seed))
        return self._detectors[seed]

    def _situation(self, state):
        detector = self.detector_for(state.get("seed"))
        thief = state["thief"]
        still_locked = {tuple(door) for door in state["locked_doors"]}
        opened = [door for door in detector.locked_doors if door not in still_locked]
        situation = {
            "position": (thief["x"], thief["y"]),
            "energy": float(thief["energy"]),
            "has_key": bool(thief["has_key"]),
            "loot_count": int(thief["loot_count"]),
            "items": {tuple(position): kind for position, kind in _pairs(state["items"])},
            "opened_door": opened[0] if opened else None,   # one key opens one door
        }
        return detector, situation


def _report_lines(plan, verdicts, energy):
    """Short, readable lines explaining the verdicts."""
    lines = []
    if plan is None:
        lines.append("Heist LOST: no plan wins with " + _number(energy) + " energy")
    else:
        steps = sum(step.steps for step in plan)
        lines.append("Heist still winnable (" + _number(energy) + " energy)")
        lines.append("Plan: " + " > ".join(step.action for step in plan)
                     + "  (" + str(steps) + " moves)")
    order = ("UP", "DOWN", "LEFT", "RIGHT", "WAIT")
    winning = [name for name in order if verdicts.get(name) == WIN]
    safe = [name for name in order if verdicts.get(name) == SAFE]
    if winning:
        lines.append("Winning move: " + ", ".join(winning))
    lines.append("Safe moves: " + (", ".join(safe) if safe else "none"))
    traps = [name for name in order if verdicts.get(name) == TRAP]
    if traps and plan is not None:
        lines.append("Avoid " + " and ".join(traps) + ": the heist could no longer be won")
    return lines


def _number(value):
    return str(int(value)) if float(value) == int(value) else ("%.1f" % value)
