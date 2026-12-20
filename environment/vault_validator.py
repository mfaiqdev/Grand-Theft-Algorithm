"""
vault_validator.py - Checks that a vault is complete and can really be won.

    problems = find_problems(vault)      # an empty list means the vault is good

The most important check plays the mission with a Breadth-First Search.  The
search does not only remember WHERE the thief is.  It remembers the whole
situation: position, key in hand, keys already taken, doors already opened and
whether loot is carried.  So a locked door is only passable if the thief really
has a key at that moment, exactly like in the game (a key opens one door and is
then used up).
"""

from algorithms.data_structures import Queue
from environment.vault import (
    EXIT, DIRECTIONS, ITEM_KEY, ITEM_GOLD, ITEM_GEM,
)
from environment.player import MAX_ENERGY

LOOT_ITEMS = (ITEM_GOLD, ITEM_GEM)

# Difficulty limits for generated vaults
MIN_SOLUTION_MOVES = 35       # shorter missions are too easy
MAX_ENERGY_SHARE = 0.8        # the shortest mission may use at most 80 % energy
MIN_GUARD_DISTANCE = 8        # guards must not start next to the thief


def find_solution(vault):
    """
    The shortest list of tiles that wins the mission (key -> door -> loot ->
    exit), or None if the vault cannot be won.  Guards are ignored.

    Walking into a locked door with a key is one move that opens the door
    without moving, so that tile appears once more in the list.
    """
    # A state is: (position, has_key, keys_taken, doors_opened, has_loot)
    start_state = (vault.start, False, frozenset(), frozenset(), False)
    came_from = {start_state: None}
    frontier = Queue([start_state])

    while frontier:
        state = frontier.dequeue()
        position, has_key, keys_taken, doors_opened, has_loot = state

        if position == vault.exit_pos and has_loot:
            path = []
            while state is not None:               # walk back to the start
                path.append(state[0])
                state = came_from[state]
            return path[::-1]

        for dx, dy in DIRECTIONS.values():
            tile = (position[0] + dx, position[1] + dy)
            if vault.is_wall(*tile):
                continue
            if vault.is_locked_door(*tile) and tile not in doors_opened:
                if not has_key:
                    continue
                # open the door: the key is used up, the thief stays put
                next_state = (position, False, keys_taken, doors_opened | {tile}, has_loot)
            else:
                new_key, new_taken, new_loot = has_key, keys_taken, has_loot
                item = vault.items.get(tile)
                if item == ITEM_KEY and tile not in keys_taken:
                    new_key, new_taken = True, keys_taken | {tile}
                if item in LOOT_ITEMS:
                    new_loot = True
                next_state = (tile, new_key, new_taken, doors_opened, new_loot)
            if next_state not in came_from:
                came_from[next_state] = state
                frontier.enqueue(next_state)
    return None


def reachable_tiles(vault, through_locked_doors=False):
    """Every tile that can be walked to from the start (a simple BFS)."""
    seen = {vault.start}
    frontier = Queue([vault.start])
    while frontier:
        x, y = frontier.dequeue()
        for dx, dy in DIRECTIONS.values():
            tile = (x + dx, y + dy)
            passable = vault.is_walkable(*tile) or (
                through_locked_doors and vault.is_locked_door(*tile))
            if passable and tile not in seen:
                seen.add(tile)
                frontier.enqueue(tile)
    return seen


def find_problems(vault):
    """Return a list of human-readable problems.  Empty list = valid vault."""
    problems = _check_contents(vault)
    if problems:
        return problems               # the other checks need these basics
    problems += _check_security(vault)
    problems += _check_reachability(vault)
    return problems


def _check_contents(vault):
    """Are all the required things on the map?"""
    problems = []
    exits = [1 for row in vault.grid for tile in row if tile == EXIT]
    if len(exits) != 1:
        problems.append("there must be exactly one exit")
    if not vault.is_walkable(*vault.start):
        problems.append("the start tile is not walkable")
    kinds = list(vault.items.values())
    if ITEM_KEY not in kinds:
        problems.append("there is no key")
    if not any(kind in LOOT_ITEMS for kind in kinds):
        problems.append("there is no loot")
    if not vault.locked_doors:
        problems.append("there is no locked door")
    for position in vault.items:
        if not vault.is_walkable(*position):
            problems.append("an item is not on a walkable tile")
    return problems


def _check_security(vault):
    """Are guard routes and cameras placed sensibly?"""
    # Imported here because security.py is only needed for this check.
    from environment.security import SecuritySystem, build_route

    problems = []
    for corners in vault.guard_routes:
        route = build_route(corners)
        if not route:
            problems.append("a guard route is empty")
            continue
        for index, tile in enumerate(route):
            following = route[(index + 1) % len(route)]
            if not vault.is_walkable(*tile):
                problems.append("a guard route crosses a wall or locked door")
                break
            if abs(tile[0] - following[0]) + abs(tile[1] - following[1]) != 1:
                problems.append("a guard route has a gap")
                break
        if _distance(route[0], vault.start) < MIN_GUARD_DISTANCE:
            problems.append("a guard starts too close to the thief")

    for setup in vault.camera_setups:
        position = (setup["x"], setup["y"])
        if not vault.is_walkable(*position):
            problems.append("a camera is inside a wall or door")
        if position in (vault.start, vault.exit_pos):
            problems.append("a camera is on the start or exit tile")
        if not setup["directions"] or any(d not in DIRECTIONS for d in setup["directions"]):
            problems.append("a camera has an invalid direction")

    if problems:
        return problems

    security = SecuritySystem(vault)
    for guard in security.guards:
        if vault.start in guard.visible_tiles:
            problems.append("a guard sees the thief at the start")
    for camera in security.cameras:
        for _direction in camera.direction_names:       # check every direction
            camera.refresh_view(vault)
            if vault.start in camera.visible_tiles:
                problems.append("a camera can see the start tile")
                break
            camera.direction_index = (camera.direction_index + 1) % len(camera.direction_names)
    return problems


def _check_reachability(vault):
    """Can the mission be completed, and is it neither broken nor trivial?"""
    problems = []
    open_now = reachable_tiles(vault)
    everything = reachable_tiles(vault, through_locked_doors=True)

    walkable = {(x, y) for y in range(vault.height) for x in range(vault.width)
                if vault.is_walkable(x, y)}
    if walkable - everything:
        problems.append("some floor tiles are cut off from the rest of the map")

    keys = [pos for pos, kind in vault.items.items() if kind == ITEM_KEY]
    if not any(pos in open_now for pos in keys):
        problems.append("no key can be reached")
    loot = [pos for pos, kind in vault.items.items() if kind in LOOT_ITEMS]
    if any(pos in open_now for pos in loot):
        problems.append("loot can be taken without opening a locked door")
    if vault.is_restricted(*vault.start):
        problems.append("the thief starts in a restricted area")

    solution = find_solution(vault)
    if solution is None:
        problems.append("the mission cannot be completed")
        return problems

    moves = len(solution) - 1
    if moves < MIN_SOLUTION_MOVES:
        problems.append("the mission is too short")
    # The most expensive case: every move made while carrying loot.
    from environment.game import CARRYING_ENERGY_COST
    if moves * CARRYING_ENERGY_COST > MAX_ENERGY * MAX_ENERGY_SHARE:
        problems.append("the mission needs too much energy")
    return problems


def _distance(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])
