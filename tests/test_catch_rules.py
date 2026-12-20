"""
test_catch_rules.py - When is the thief caught?

A guard on, beside, or diagonally next to the thief catches it.  The one
exception: a diagonal neighbour cannot reach across a corner where both tiles
at that corner are walls.  A thief that steps next to a guard is caught even if
the guard walks away in the same tick.
"""

import unittest

from environment.game import (
    Game, ACTION_RIGHT, STATUS_CAUGHT, STATUS_PLAYING,
)
from environment.security import SecuritySystem
from environment.vault import Vault

OPEN_ROOM = ["#####", "#...#", "#...#", "#...#", "#####"]
# The two tiles beside the diagonal pair at (1,1)/(2,2) are both walls.
SOLID_CORNER = ["####", "#.##", "##.#", "####"]


def system_with_one_guard_at(vault, tile):
    security = SecuritySystem(vault)
    guard = security.guards[0]
    guard.x, guard.y = tile
    return security


def vault_from(layout):
    return Vault(layout, restricted_zones=[], guard_routes=[[(1, 1), (1, 2)]], camera_setups=[])


class TestWhoTouchesTheThief(unittest.TestCase):
    def setUp(self):
        self.vault = vault_from(OPEN_ROOM)

    def touching(self, guard_tile, thief_tile):
        security = system_with_one_guard_at(self.vault, guard_tile)
        return security.guard_is_touching(thief_tile, self.vault)

    def test_on_the_same_tile(self):
        self.assertTrue(self.touching((2, 2), (2, 2)))

    def test_beside(self):
        self.assertTrue(self.touching((2, 2), (3, 2)))
        self.assertTrue(self.touching((2, 2), (2, 1)))

    def test_diagonal_with_an_open_corner(self):
        self.assertTrue(self.touching((1, 1), (2, 2)))
        self.assertTrue(self.touching((3, 3), (2, 2)))

    def test_two_tiles_away_is_not_a_catch(self):
        self.assertFalse(self.touching((1, 2), (3, 2)))
        self.assertFalse(self.touching((1, 1), (3, 3)))

    def test_diagonal_across_a_solid_corner_is_not_a_catch(self):
        vault = vault_from(SOLID_CORNER)
        security = system_with_one_guard_at(vault, (1, 1))
        self.assertFalse(security.guard_is_touching((2, 2), vault))

    def test_without_a_vault_a_diagonal_always_counts(self):
        security = system_with_one_guard_at(vault_from(SOLID_CORNER), (1, 1))
        self.assertTrue(security.guard_is_touching((2, 2)))


class TestSteppingNextToAGuard(unittest.TestCase):
    def setUp(self):
        self.game = Game(seed=17)
        self.guard = self.game.security.guards[0]

    def place(self, thief, guard):
        self.game.thief.x, self.game.thief.y = thief
        self.guard.x, self.guard.y = guard

    def test_a_diagonal_guard_catches_the_thief_in_a_real_game(self):
        x, y = self.game.thief.position
        for dx, dy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
            if (self.game.vault.is_walkable(x + dx, y + dy)
                    and self.game.vault.is_walkable(x + dx, y)):
                self.place((x, y), (x + dx, y + dy))
                self.game.security.refresh_views(self.game.vault)
                self.assertTrue(self.game.security.guard_is_touching(
                    self.game.thief.position, self.game.vault))
                return
        self.skipTest("no open diagonal beside the start tile on this vault")

    def test_stepping_next_to_a_guard_is_enough_even_if_it_walks_away(self):
        x, y = self.game.thief.position
        self.assertTrue(self.game.vault.is_walkable(x + 1, y))
        far = (x + 9, y)

        def guard_walks_away(vault, thief_pos, alert_level, last_known_pos):
            self.guard.x, self.guard.y = far              # gone before the end of the tick
            return False, False

        self.place((x, y), (x + 2, y))                    # one tile between them
        self.game.security.update = guard_walks_away
        self.game.step(ACTION_RIGHT)                      # the thief steps up beside the guard
        self.assertEqual(self.game.status, STATUS_CAUGHT)

    def test_a_thief_two_tiles_away_is_still_free(self):
        x, y = self.game.thief.position
        self.place((x, y), (x + 3, y))
        self.assertEqual(self.game.status, STATUS_PLAYING)
        self.assertFalse(self.game.security.guard_is_touching(
            self.game.thief.position, self.game.vault))


if __name__ == "__main__":
    unittest.main()
