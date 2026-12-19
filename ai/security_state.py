"""
security_state.py - What the Security AI can observe.

The Q-learning table needs the situation as one small, fixed value, so we
describe it with a tuple of six numbers:

    (zone, alert, doors, loot_distance, open_door, free_guard)

Security does NOT know where the thief really is.  It only knows where the
thief was last SEEN (game.last_known_pos).
"""

from environment.game import ALERT_NAMES
from environment.security import manhattan_distance, MODE_PATROL
from environment.vault import ITEM_GOLD, ITEM_GEM, OPEN_DOOR

# The map is split into four quarters
ZONE_UNKNOWN = 0
ZONE_NAMES = ["unknown", "top-left", "top-right", "bottom-left", "bottom-right"]

# How far the last sighting is from the nearest loot
LOOT_UNKNOWN = 0
LOOT_NEAR = 1
LOOT_MEDIUM = 2
LOOT_FAR = 3
LOOT_NAMES = ["unknown", "near", "medium", "far"]

# How far the nearest FREE guard (one that is only patrolling) is from the
# last sighting.  Only a free guard can be sent.
GUARD_NONE = 0        # no free guard, or the thief has not been seen
GUARD_NEAR = 1
GUARD_MEDIUM = 2
GUARD_FAR = 3
GUARD_NAMES = ["none", "near", "medium", "far"]

NEAR_LIMIT = 5        # this many tiles or fewer counts as near
MEDIUM_LIMIT = 12     # this many tiles or fewer counts as medium


def get_zone(game):
    """Which quarter of the map the thief was last seen in."""
    if game.last_known_pos is None:
        return ZONE_UNKNOWN
    x, y = game.last_known_pos
    zone = 1
    if x >= game.vault.width // 2:
        zone += 1             # right half
    if y >= game.vault.height // 2:
        zone += 2             # bottom half
    return zone


def get_loot_distance(game):
    """Near, medium or far: from the last sighting to the closest loot."""
    loot = [position for position, item in game.vault.items.items()
            if item in (ITEM_GOLD, ITEM_GEM)]
    if game.last_known_pos is None or not loot:
        return LOOT_UNKNOWN
    distance = min(manhattan_distance(game.last_known_pos, position)
                   for position in loot)
    if distance <= NEAR_LIMIT:
        return LOOT_NEAR
    if distance <= MEDIUM_LIMIT:
        return LOOT_MEDIUM
    return LOOT_FAR


def get_open_door(game):
    """1 if a door the thief opened is still open (LOCK DOOR could close it)."""
    for row in game.vault.grid:
        if OPEN_DOOR in row:
            return 1
    return 0


def get_free_guard(game):
    """How far the nearest patrolling guard is from the last sighting."""
    if game.last_known_pos is None:
        return GUARD_NONE
    free = [guard for guard in game.security.guards if guard.mode == MODE_PATROL]
    if not free:
        return GUARD_NONE
    distance = min(manhattan_distance(guard.position, game.last_known_pos)
                   for guard in free)
    if distance <= NEAR_LIMIT:
        return GUARD_NEAR
    if distance <= MEDIUM_LIMIT:
        return GUARD_MEDIUM
    return GUARD_FAR


def get_security_state(game):
    """The whole situation as one tuple, ready for the Q-table."""
    return (
        get_zone(game),
        game.alert_level,
        len(game.vault.locked_door_positions()),  # doors still locked
        get_loot_distance(game),
        get_open_door(game),                      # can a door be locked again?
        get_free_guard(game),                     # can a guard be sent?
    )


def describe_state(state):
    """The tuple in words, for printing."""
    zone, alert, doors, loot_distance, open_door, free_guard = state
    return (f"zone: {ZONE_NAMES[zone]}, alert: {ALERT_NAMES[alert]}, "
            f"locked doors: {doors}, "
            f"loot: {LOOT_NAMES[loot_distance]}, "
            f"open door: {'yes' if open_door else 'no'}, "
            f"free guard: {GUARD_NAMES[free_guard]}")
