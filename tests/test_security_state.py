"""Tests for what the Security AI can observe."""

import unittest

from ai.security_state import (
    get_security_state, get_zone, get_loot_distance, describe_state,
    get_open_door, get_free_guard,
    ZONE_UNKNOWN, LOOT_UNKNOWN, LOOT_NEAR, GUARD_NONE, GUARD_NEAR,
)
from environment.security import MODE_CHASE
from environment.game import Game, ALERT_CALM
from environment.vault import ITEM_GOLD, ITEM_GEM


class TestSecurityState(unittest.TestCase):
    def setUp(self):
        self.game = Game()

    def test_nothing_is_known_at_the_start(self):
        zone, alert, doors, loot, open_door, free_guard = get_security_state(self.game)
        self.assertEqual(zone, ZONE_UNKNOWN)
        self.assertEqual(alert, ALERT_CALM)
        self.assertEqual(doors, len(self.game.vault.locked_door_positions()))
        self.assertEqual(loot, LOOT_UNKNOWN)
        self.assertEqual(open_door, 0)
        self.assertEqual(free_guard, GUARD_NONE)

    def test_each_quarter_of_the_map_has_its_own_zone(self):
        right = self.game.vault.width - 1
        bottom = self.game.vault.height - 1
        corners = [(0, 0), (right, 0), (0, bottom), (right, bottom)]
        for expected, corner in enumerate(corners, start=1):
            self.game.last_known_pos = corner
            self.assertEqual(get_zone(self.game), expected)

    def test_sighting_on_the_loot_counts_as_near(self):
        for position, item in self.game.vault.items.items():
            if item in (ITEM_GOLD, ITEM_GEM):
                self.game.last_known_pos = position
        self.assertEqual(get_loot_distance(self.game), LOOT_NEAR)

    def test_thief_position_stays_hidden_until_seen(self):
        before = get_security_state(self.game)
        self.game.thief.move_to(self.game.vault.width - 2, 1)
        self.assertEqual(get_security_state(self.game), before)

    def test_state_can_be_used_by_the_q_table_and_printed(self):
        state = get_security_state(self.game)
        hash(state)          # a Q-table key must be hashable
        self.assertIn("alert: CALM", describe_state(state))


class TestOpenDoorAndFreeGuard(unittest.TestCase):
    def setUp(self):
        self.game = Game(seed=5)

    def test_open_door_is_zero_until_a_door_is_opened(self):
        self.assertEqual(get_open_door(self.game), 0)
        self.game.vault.unlock_door(*self.game.vault.locked_door_positions()[0])
        self.assertEqual(get_open_door(self.game), 1)

    def test_open_door_goes_back_to_zero_when_it_is_locked_again(self):
        door = self.game.vault.locked_door_positions()[0]
        self.game.vault.unlock_door(*door)
        self.game.last_known_pos = (1, 1)
        self.game._lock_a_door()
        self.assertEqual(get_open_door(self.game), 0)

    def test_no_free_guard_is_reported_before_the_thief_is_seen(self):
        self.assertEqual(get_free_guard(self.game), GUARD_NONE)

    def test_a_guard_on_the_spot_counts_as_near(self):
        guard = self.game.security.guards[0]
        self.game.last_known_pos = guard.position
        self.assertEqual(get_free_guard(self.game), GUARD_NEAR)

    def test_a_chasing_guard_is_not_free(self):
        self.game.last_known_pos = self.game.security.guards[0].position
        for guard in self.game.security.guards:
            guard.mode = MODE_CHASE
        self.assertEqual(get_free_guard(self.game), GUARD_NONE)

    def test_the_new_state_has_six_parts(self):
        self.assertEqual(len(get_security_state(self.game)), 6)


if __name__ == "__main__":
    unittest.main()
