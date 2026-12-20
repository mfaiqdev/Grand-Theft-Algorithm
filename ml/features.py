"""
features.py - Describe a tile with numbers, using only what is known NOW.

    extractor = FeatureExtractor(game)
    numbers = extractor.features_for((x, y))      # same order as FEATURE_NAMES

Rules that keep the model honest:
    * nothing about the future is used
    * no x/y position and no seed, so the model cannot memorise a map
"""

from algorithms.data_structures import Queue
from environment.security import (
    CAMERA_TURN_TICKS, CAMERA_VIEW_RANGE, MODE_CHASE, compute_visible_tiles,
    manhattan_distance,
)
from environment.vault import DIRECTIONS, DOOR, LOCKED_DOOR, OPEN_DOOR

FAR = 60                  # used when there is no camera / guard / path
NEVER = 99                # a camera never looks at this tile

FEATURE_NAMES = [
    "camera_distance",           # tiles to the nearest camera
    "in_camera_view",            # 1 if a camera sees the tile now
    "cameras_covering",          # cameras that see it in ANY of their directions
    "ticks_until_camera_view",   # 0 = seen now, 99 = never
    "guard_distance",            # straight (Manhattan) distance to nearest guard
    "guard_walk_distance",       # walking distance around walls
    "in_guard_view",             # 1 if a guard sees the tile now
    "guard_facing_tile",         # 1 if the nearest guard looks toward the tile
    "guards_within_6",           # guards at most 6 tiles away
    "chasing_guards",            # guards that are chasing or investigating
    "chase_target_distance",     # tiles to the nearest chase target
    "patrol_route_distance",     # tiles to the nearest patrol route
    "alert_level",               # 0 calm, 1 suspicious, 2 alarm
    "locked_doors",              # doors still locked
    "is_door",                   # 1 if the tile is a doorway
    "is_restricted",             # 1 inside a restricted zone
    "open_neighbours",           # walkable tiles touching this one (0-4)
    "open_space",                # walkable tiles in the 5 x 5 square around it
]


class FeatureExtractor:
    """
    Reads the game's CURRENT state.  Things that are the same for every tile
    are worked out once in refresh(); call refresh() after each game step.
    """

    def __init__(self, game):
        self.game = game
        self._sweep_cache = {}
        self.refresh()

    def refresh(self):
        game = self.game
        vault = game.vault
        self.guards = game.security.guards
        self.cameras = game.security.cameras
        self.route_tiles = {tile for guard in self.guards for tile in guard.route}
        self.walk = _walking_distances(vault, [g.position for g in self.guards])
        # For each camera: (ticks until it looks this way, tiles it then sees)
        self.sweeps = [self._camera_sweep(number, camera)
                       for number, camera in enumerate(self.cameras)]

    def _camera_sweep(self, number, camera):
        vault = self.game.vault
        count = len(camera.direction_names)
        sweep = []
        for ahead in range(count):
            index = (camera.direction_index + ahead) % count
            wait = 0 if ahead == 0 else (
                CAMERA_TURN_TICKS - camera.turn_timer + (ahead - 1) * CAMERA_TURN_TICKS)
            key = (number, index, len(vault.locked_doors))
            if key not in self._sweep_cache:
                facing = DIRECTIONS[camera.direction_names[index]]
                self._sweep_cache[key] = compute_visible_tiles(
                    vault, camera.position, facing, CAMERA_VIEW_RANGE)
            sweep.append((wait, self._sweep_cache[key]))
        return sweep

    def features_for(self, tile):
        """The list of numbers for one tile, in FEATURE_NAMES order."""
        vault = self.game.vault
        x, y = tile

        camera_distance = min((manhattan_distance(c.position, tile) for c in self.cameras),
                              default=FAR)
        in_camera_view = int(any(tile in c.visible_tiles for c in self.cameras))
        covering = 0
        until_view = NEVER
        for sweep in self.sweeps:
            waits = [wait for wait, seen in sweep if tile in seen]
            if waits:
                covering += 1
                until_view = min(until_view, min(waits))

        distances = [manhattan_distance(g.position, tile) for g in self.guards]
        guard_distance = min(distances, default=FAR)
        facing_tile = 0
        if self.guards:
            nearest = self.guards[distances.index(guard_distance)]
            fx, fy = nearest.facing
            facing_tile = int((x - nearest.x) * fx + (y - nearest.y) * fy > 0)
        chasing = [g for g in self.guards if g.mode == MODE_CHASE]
        target_distance = min((manhattan_distance(g.target, tile) for g in chasing
                               if g.target is not None), default=FAR)

        neighbours = sum(vault.is_walkable(x + dx, y + dy) for dx, dy in DIRECTIONS.values())
        open_space = sum(vault.is_walkable(x + dx, y + dy)
                         for dx in range(-2, 3) for dy in range(-2, 3))

        return [
            camera_distance,
            in_camera_view,
            covering,
            until_view,
            guard_distance,
            self.walk.get(tile, FAR),
            int(any(tile in g.visible_tiles for g in self.guards)),
            facing_tile,
            sum(d <= 6 for d in distances),
            len(chasing),
            target_distance,
            min((manhattan_distance(t, tile) for t in self.route_tiles), default=FAR),
            self.game.alert_level,
            len(vault.locked_doors),
            int(vault.tile_at(x, y) in (DOOR, LOCKED_DOOR, OPEN_DOOR)),
            int(vault.is_restricted(x, y)),
            neighbours,
            open_space,
        ]


def _walking_distances(vault, sources):
    """BFS from all guards at once: tile -> steps from the closest guard."""
    distance = {tile: 0 for tile in sources}
    frontier = Queue(list(distance))
    while frontier:
        x, y = frontier.dequeue()
        for dx, dy in DIRECTIONS.values():
            tile = (x + dx, y + dy)
            if tile not in distance and vault.is_walkable(*tile):
                distance[tile] = distance[(x, y)] + 1
                frontier.enqueue(tile)
    return distance
