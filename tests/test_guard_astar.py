"""Tests for guards chasing with A*."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from algorithms import astar
from environment.game import Game, ALERT_CALM
from environment.security import (
    Guard, MODE_CHASE, MODE_PATROL, MODE_RETURN, GUARD_GIVE_UP_TICKS,
    GUARD_CHASE_INTERVAL, manhattan_distance,
)
from environment.vault import Vault

# A wall between left and right, open only at the bottom
WALL_LAYOUT = [
    "#########",
    "#...#...#",
    "#...#...#",
    "#...#...#",
    "#.......#",
    "#########",
]
SPLIT_LAYOUT = ["#########", "#...#...#", "#########"]      # no way across
DOOR_LAYOUT = ["#########", "#...D...#", "#########"]       # locked door in between


def vault_from(layout):
    return Vault(layout, restricted_zones=[], guard_routes=[], camera_setups=[])


def chasing_guard(position, target):
    guard = Guard([position])
    guard.mode = MODE_CHASE
    guard.target = target
    return guard


def walk_to_target(test, guard, vault, limit=200):
    """Chase step by step and check every move.  Returns the tiles visited."""
    visited = [guard.position]
    for _ in range(limit):
        if guard.position == guard.target:
            return visited
        guard._chase_step(vault)
        test.assertEqual(manhattan_distance(visited[-1], guard.position), 1)
        test.assertTrue(vault.is_walkable(*guard.position))
        visited.append(guard.position)
    test.fail("the guard never reached the target")


class TestChaseWithAStar(unittest.TestCase):
    def test_guard_walks_around_a_wall(self):
        vault = vault_from(WALL_LAYOUT)
        guard = chasing_guard((3, 1), (5, 1))        # greedy movement got stuck here
        visited = walk_to_target(self, guard, vault)
        self.assertIn((4, 4), visited)               # through the gap
        self.assertEqual(len(visited) - 1, 8)        # a shortest path

    def test_one_step_per_chase_step(self):
        guard = chasing_guard((1, 1), (7, 1))
        path = astar.find_path(vault_from(WALL_LAYOUT), (1, 1), (7, 1))
        guard._chase_step(vault_from(WALL_LAYOUT))
        self.assertEqual(guard.position, path[1])

    def test_guard_moves_only_on_its_movement_ticks(self):
        vault = vault_from(WALL_LAYOUT)
        guard = chasing_guard((1, 1), (7, 1))
        positions = [guard.position]
        for _ in range(6):
            guard.update(vault, (7, 1), ALERT_CALM, None)
            positions.append(guard.position)
        moves = sum(a != b for a, b in zip(positions, positions[1:]))
        self.assertEqual(moves, 6 // GUARD_CHASE_INTERVAL)

    def test_path_follows_a_changed_target(self):
        vault = vault_from(WALL_LAYOUT)
        guard = chasing_guard((3, 2), (5, 1))
        guard._chase_step(vault)
        self.assertEqual(guard.position, (3, 3))     # heading for the gap
        guard.target = (1, 1)                        # the target moved
        guard._chase_step(vault)
        self.assertLess(manhattan_distance(guard.position, (1, 1)),
                        manhattan_distance((3, 3), (1, 1)))
        walk_to_target(self, guard, vault)

    def test_guard_follows_a_moving_thief(self):
        vault = vault_from(WALL_LAYOUT)
        guard = chasing_guard((1, 1), (5, 4))
        for thief in [(5, 4), (6, 4), (7, 4), (7, 3), (7, 2)]:
            guard.target = thief
            before = len(astar.find_path(vault, guard.position, thief))
            guard._chase_step(vault)
            self.assertEqual(len(astar.find_path(vault, guard.position, thief)), before - 1)

    def test_seen_thief_becomes_the_new_target(self):
        vault = vault_from(WALL_LAYOUT)
        guard = Guard([(1, 1)])
        guard.facing = (1, 0)
        guard.update(vault, (3, 1), ALERT_CALM, None)
        self.assertEqual((guard.mode, guard.target), (MODE_CHASE, (3, 1)))
        guard.update(vault, (3, 2), ALERT_CALM, None)
        self.assertEqual(guard.target, (3, 2))

    def test_unreachable_target_means_waiting(self):
        for layout in (SPLIT_LAYOUT, DOOR_LAYOUT):
            guard = chasing_guard((2, 1), (6, 1))
            vault = vault_from(layout)
            for _ in range(5):
                guard._chase_step(vault)
            self.assertEqual(guard.position, (2, 1))
            self.assertEqual(guard.trail, [])

    def test_guard_uses_a_door_once_it_is_unlocked(self):
        vault = vault_from(DOOR_LAYOUT)
        vault.unlock_door(4, 1)
        walk_to_target(self, chasing_guard((2, 1), (6, 1)), vault)

    def test_patrol_chase_return_cycle(self):
        vault = vault_from(WALL_LAYOUT)
        route = [(1, 1), (2, 1), (2, 2), (1, 2)]
        guard = Guard(route)
        nobody = (99, 99)                             # a thief the guard can never see
        guard.facing = (1, 0)
        guard.update(vault, (3, 1), ALERT_CALM, None)
        self.assertEqual(guard.mode, MODE_CHASE)
        guard.target = (5, 1)
        # A guard that cannot see the thief still walks to the last sighting and
        # gives up GUARD_GIVE_UP_TICKS after it could have arrived.
        for _ in range(100):
            guard.update(vault, nobody, ALERT_CALM, None)
            if guard.mode == MODE_RETURN:
                break
        self.assertEqual(guard.mode, MODE_RETURN)
        for _ in range(100):
            guard.update(vault, nobody, ALERT_CALM, None)
            self.assertTrue(vault.is_walkable(*guard.position))
            if guard.mode == MODE_PATROL:
                break
        self.assertEqual(guard.mode, MODE_PATROL)
        self.assertIn(guard.position, route)

    def test_chasing_in_the_fixed_vault_goes_through_doorways(self):
        vault = Vault()
        walk_to_target(self, chasing_guard((10, 8), (7, 12)), vault)

    def test_chasing_across_generated_vaults(self):
        for seed in range(20):
            game = Game(seed=seed)
            guard = game.security.guards[0]
            guard.mode, guard.target = MODE_CHASE, game.vault.start
            walk_to_target(self, guard, game.vault)


if __name__ == "__main__":
    unittest.main()
