"""
vault_generator.py - Builds a new, playable vault from a seed number.

    vault = Vault(seed=101)          always the same vault for seed 101
    vault = generate_vault()         a random vault (vault.seed says which one)

Every generated vault has the same simple idea as the demo map: ROOMS along a
CORRIDOR.  The generator works in these steps:

    1. choose a style: corridor going left-right, or top-to-bottom
    2. split both sides of the corridor into rooms of random sizes
    3. give every room a door to the corridor (some rooms also connect)
    4. pick the vault room (LOCKED door), start room, exit room and key room
    5. place shelves/pillars, items, cameras and guard patrols
    6. check the result with vault_validator.py; if it fails, try again

All random choices come from our own random.Random(seed) object, so the same
seed always gives the same vault and Python's global randomness is untouched.
"""

import random

from environment.vault import (
    Vault, WALL, FLOOR, DOOR, LOCKED_DOOR, EXIT,
    START_SYMBOL, KEY_SYMBOL, GOLD_SYMBOL, GEM_SYMBOL, ENERGY_SYMBOL,
)
from environment.vault_validator import find_problems
from environment.seeds import random_seed

MAP_WIDTH = 28
MAP_HEIGHT = 16
CORRIDOR_SIZE = 2             # the corridor is 2 tiles wide
MAX_ATTEMPTS = 200            # give up after this many rejected layouts


class VaultGenerationError(Exception):
    """Raised when no valid vault could be built for a seed."""


class Room:
    """A rectangle of floor.  x1, y1 is the top-left tile, x2, y2 the bottom-right."""

    def __init__(self, x1, y1, x2, y2, side):
        self.x1, self.y1, self.x2, self.y2 = x1, y1, x2, y2
        self.side = side                       # which side of the corridor: 0 or 1

    def tiles(self):
        return [(x, y) for y in range(self.y1, self.y2 + 1)
                for x in range(self.x1, self.x2 + 1)]

    def center(self):
        return ((self.x1 + self.x2) // 2, (self.y1 + self.y2) // 2)

    def rectangle(self):
        return (self.x1, self.y1, self.x2, self.y2)


# ---------------------------------------------------------------------------
# Public functions
# ---------------------------------------------------------------------------
def generate_vault(seed=None):
    """Return a generated Vault.  With no seed, a random seed is chosen."""
    if seed is None:
        seed = random_seed()
    return Vault(seed=seed)


def generate_vault_data(seed, max_attempts=MAX_ATTEMPTS):
    """
    Build the data for the vault with this seed: a dictionary with "layout",
    "restricted_zones", "guard_routes" and "camera_setups".

    Layouts that fail the checks are thrown away and a new one is built.
    """
    if not isinstance(seed, int) or seed < 0:
        raise ValueError("A seed must be a whole number, 0 or higher.")
    rng = random.Random(seed)
    problems = ["no attempt was made"]
    for _attempt in range(max_attempts):
        data = _build_candidate(rng)
        if data is None:
            continue
        problems = find_problems(Vault(**data))
        if not problems:
            return data
    raise VaultGenerationError(
        "Could not build a valid vault for seed " + str(seed) + " after "
        + str(max_attempts) + " attempts. Last problems: " + "; ".join(problems))


# ---------------------------------------------------------------------------
# Building one candidate layout
# ---------------------------------------------------------------------------
def _build_candidate(rng):
    """Build one random layout.  Returns None if there was no room for something."""
    grid = [[WALL] * MAP_WIDTH for _ in range(MAP_HEIGHT)]

    if rng.random() < 0.5:
        rooms, corridor, doorways = _horizontal_plan(rng)
    else:
        rooms, corridor, doorways = _vertical_plan(rng)

    for area in rooms + [corridor]:
        for x, y in area.tiles():
            grid[y][x] = FLOOR

    # ---- choose the special rooms ----------------------------------------
    vault_room = rng.choice(rooms)
    others = [room for room in rooms if room is not vault_room]
    start_room = rng.choice(others)
    far_rooms = [room for room in others
                 if _distance(room.center(), start_room.center()) >= 12]
    if not far_rooms:
        return None
    exit_room = rng.choice(far_rooms)
    key_room = rng.choice([room for room in others if room is not start_room])
    office_choices = [room for room in others
                      if room not in (start_room, exit_room)]
    office_room = rng.choice(office_choices)

    # ---- doors -------------------------------------------------------------
    _add_doors(rng, grid, rooms, doorways, vault_room)

    # ---- shelves and pillars inside rooms ---------------------------------
    for room in rooms:
        _add_obstacles(rng, grid, room)

    # ---- start, exit and items ----------------------------------------------
    used = set()                                   # tiles that already hold something

    def place(room, symbol):
        free = [tile for tile in room.tiles()
                if grid[tile[1]][tile[0]] == FLOOR and tile not in used]
        if not free:
            return None
        x, y = rng.choice(free)
        grid[y][x] = symbol
        used.add((x, y))
        return (x, y)

    start = place(start_room, START_SYMBOL)
    if start is None or place(exit_room, EXIT) is None or place(key_room, KEY_SYMBOL) is None:
        return None

    place(vault_room, GEM_SYMBOL)
    for _ in range(rng.randint(1, 2)):
        place(vault_room, GOLD_SYMBOL)

    energy_areas = [room for room in rooms if room is not vault_room] + [corridor]
    for area in rng.sample(energy_areas, rng.randint(2, 3)):
        place(area, ENERGY_SYMBOL)

    # ---- security -----------------------------------------------------------
    cameras = _choose_cameras(rng, grid, rooms, corridor, vault_room, office_room,
                              start_room, used)
    guard_routes = _choose_guard_routes(rng, rooms, corridor, start_room,
                                        vault_room, start)

    return {
        "layout": ["".join(row) for row in grid],
        "restricted_zones": [vault_room.rectangle(), office_room.rectangle()],
        "guard_routes": guard_routes,
        "camera_setups": cameras,
    }


# ---------------------------------------------------------------------------
# Floor plans
# ---------------------------------------------------------------------------
def _split(rng, first, last, pieces, smallest):
    """
    Cut the line first..last into 'pieces' parts, leaving 1 tile of wall
    between parts.  Returns a list of (start, end) pairs.
    """
    free = (last - first + 1) - (pieces - 1)       # tiles left after the walls
    sizes = [smallest] * pieces
    for _ in range(free - smallest * pieces):      # hand out the spare tiles
        sizes[rng.randrange(pieces)] += 1
    parts = []
    position = first
    for size in sizes:
        parts.append((position, position + size - 1))
        position += size + 1                       # +1 skips the wall
    return parts


def _horizontal_plan(rng):
    """Rooms above and below a corridor that runs left to right."""
    top_height = rng.randint(4, 6)
    corridor_y = 1 + top_height + 1                # first corridor row
    bottom_y = corridor_y + CORRIDOR_SIZE + 1      # first bottom-room row
    corridor = Room(1, corridor_y, MAP_WIDTH - 2, corridor_y + CORRIDOR_SIZE - 1, None)

    rooms = []
    doorways = {}                                  # room -> possible corridor doors
    bands = [(0, 1, corridor_y - 2, corridor_y - 1),
             (1, bottom_y, MAP_HEIGHT - 2, bottom_y - 1)]
    for side, y1, y2, wall_y in bands:
        for x1, x2 in _split(rng, 1, MAP_WIDTH - 2, rng.randint(3, 4), 4):
            room = Room(x1, y1, x2, y2, side)
            rooms.append(room)
            doorways[room] = [(x, wall_y) for x in range(x1, x2 + 1)]
    return rooms, corridor, doorways


def _vertical_plan(rng):
    """Rooms left and right of a corridor that runs top to bottom."""
    left_width = rng.randint(8, 14)
    corridor_x = 1 + left_width + 1
    right_x = corridor_x + CORRIDOR_SIZE + 1
    corridor = Room(corridor_x, 1, corridor_x + CORRIDOR_SIZE - 1, MAP_HEIGHT - 2, None)

    rooms = []
    doorways = {}
    bands = [(0, 1, corridor_x - 2, corridor_x - 1),
             (1, right_x, MAP_WIDTH - 2, right_x - 1)]
    for side, x1, x2, wall_x in bands:
        for y1, y2 in _split(rng, 1, MAP_HEIGHT - 2, rng.randint(2, 3), 3):
            room = Room(x1, y1, x2, y2, side)
            rooms.append(room)
            doorways[room] = [(wall_x, y) for y in range(y1, y2 + 1)]
    return rooms, corridor, doorways


# ---------------------------------------------------------------------------
# Doors and obstacles
# ---------------------------------------------------------------------------
def _add_doors(rng, grid, rooms, doorways, vault_room):
    """One door from each room to the corridor, plus some room-to-room doors."""
    for room in rooms:
        x, y = rng.choice(doorways[room])
        grid[y][x] = LOCKED_DOOR if room is vault_room else DOOR

    # Sometimes the vault has a second locked door.  One key opens only one.
    if rng.random() < 0.25:
        first = next((x, y) for x, y in doorways[vault_room] if grid[y][x] == LOCKED_DOOR)
        free = [tile for tile in doorways[vault_room] if _distance(tile, first) > 1]
        if free:
            x, y = rng.choice(free)
            grid[y][x] = LOCKED_DOOR

    # Doors between neighbouring rooms create alternative routes.
    # The vault never gets one, so its only way in is a locked door.
    for first, second in zip(rooms, rooms[1:]):
        if first.side != second.side or vault_room in (first, second):
            continue
        if rng.random() >= 0.35:
            continue
        if second.x1 == first.x2 + 2:                      # side by side
            y = rng.randint(max(first.y1, second.y1), min(first.y2, second.y2))
            grid[y][first.x2 + 1] = DOOR
        else:                                              # one above the other
            x = rng.randint(max(first.x1, second.x1), min(first.x2, second.x2))
            grid[first.y2 + 1][x] = DOOR


def _add_obstacles(rng, grid, room):
    """
    Put small wall blocks (shelves, pillars) inside a room.  They never touch
    the room's outer ring of tiles, so they cannot block a door or cut the
    room in two.
    """
    inner_width = room.x2 - room.x1 - 1
    inner_height = room.y2 - room.y1 - 1
    if inner_width < 2 or inner_height < 2:
        return
    for _ in range(rng.randint(1, 3)):
        width = rng.randint(1, min(3, inner_width))
        height = rng.randint(1, min(2, inner_height))
        left = rng.randint(room.x1 + 1, room.x2 - width)
        top = rng.randint(room.y1 + 1, room.y2 - height)
        for y in range(top, top + height):
            for x in range(left, left + width):
                grid[y][x] = WALL


# ---------------------------------------------------------------------------
# Cameras and guards
# ---------------------------------------------------------------------------
def _corner_cameras(room):
    """The four corners of a room, each looking back into the room."""
    return [
        (room.x1, room.y1, ["right", "down"]),
        (room.x2, room.y1, ["down", "left"]),
        (room.x2, room.y2, ["left", "up"]),
        (room.x1, room.y2, ["up", "right"]),
    ]


def _choose_cameras(rng, grid, rooms, corridor, vault_room, office_room, start_room, used):
    """A camera in the vault and the office, plus one or two more."""
    areas = [vault_room, office_room, corridor]
    spare = [room for room in rooms
             if room not in (vault_room, office_room, start_room)]
    if spare and rng.random() < 0.5:
        areas.append(rng.choice(spare))

    cameras = []
    for area in areas:
        corners = [corner for corner in _corner_cameras(area)
                   if grid[corner[1]][corner[0]] == FLOOR
                   and (corner[0], corner[1]) not in used]
        if corners:
            x, y, directions = rng.choice(corners)
            used.add((x, y))
            cameras.append({"x": x, "y": y, "directions": directions})
    return cameras


def _ring_route(rng, x1, y1, x2, y2, away_from):
    """
    A loop around a rectangle.  The guard starts at the corner that is
    farthest from the thief, and walks clockwise or anticlockwise.
    """
    corners = [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]
    if rng.random() < 0.5:
        corners.reverse()
    far = max(range(4), key=lambda i: _distance(corners[i], away_from))
    return corners[far:] + corners[:far]


def _choose_guard_routes(rng, rooms, corridor, start_room, vault_room, start):
    """One guard patrols the corridor; one or two more patrol rooms."""
    if corridor.x2 - corridor.x1 > corridor.y2 - corridor.y1:      # left-right
        x1 = rng.randint(corridor.x1, corridor.x1 + 6)
        x2 = rng.randint(corridor.x2 - 6, corridor.x2)
        routes = [_ring_route(rng, x1, corridor.y1, x2, corridor.y2, start)]
    else:                                                          # top-bottom
        y1 = rng.randint(corridor.y1, corridor.y1 + 3)
        y2 = rng.randint(corridor.y2 - 3, corridor.y2)
        routes = [_ring_route(rng, corridor.x1, y1, corridor.x2, y2, start)]

    choices = [room for room in rooms if room not in (start_room, vault_room)]
    for room in rng.sample(choices, rng.randint(1, 2)):
        routes.append(_ring_route(rng, *room.rectangle(), away_from=start))
    return routes


def _distance(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])
