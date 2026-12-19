"""Tests for what the Security AI can observe."""

import unittest

from ai.security_state import (
    get_security_state, get_zone, get_loot_distance, describe_state,
    ZONE_UNKNOWN, LOOT_UNKNOWN, LOOT_NEAR,
)
from environment.game import Game, ALERT_CALM
from environment.vault import ITEM_GOLD, ITEM_GEM


class TestSecurityState(unittest.TestCase):
    def setUp(self):
        self.game = Game()

    def test_nothing_is_known_at_the_start(self):
        zone, alert, doors, loot = get_security_state(self.game)
        self.assertEqual(zone, ZONE_UNKNOWN)
        self.assertEqual(alert, ALERT_CALM)
        self.assertEqual(doors, len(self.game.vault.locked_door_positions()))
        self.assertEqual(loot, LOOT_UNKNOWN)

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


if __name__ == "__main__":
    unittest.main()
