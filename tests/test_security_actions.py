"""Tests for the actions the security side can take."""

import unittest

from environment.game import (
    Game, ACTION_WAIT, ALERT_CALM, ALERT_SUSPICIOUS, ALERT_ALARM,
    SECURITY_WAIT, SECURITY_RAISE_ALERT, SECURITY_LOWER_ALERT,
    SECURITY_LOCK_DOOR, SECURITY_SEND_GUARD, SECURITY_ACTION_NAMES,
    DOOR_LOCK_TICKS,
    DOOR_COOLDOWN_TICKS,
)
from environment.security import MODE_PATROL, MODE_CHASE


class TestAlertActions(unittest.TestCase):
    def setUp(self):
        # No guards or cameras, so only our actions can change the alert
        self.game = Game(with_security=False)

    def test_wait_or_no_action_changes_nothing(self):
        self.game.step(ACTION_WAIT)
        self.game.step(ACTION_WAIT, SECURITY_WAIT)
        self.assertEqual(self.game.alert_level, ALERT_CALM)

    def test_raise_goes_up_one_level_and_stops_at_alarm(self):
        for expected in (ALERT_SUSPICIOUS, ALERT_ALARM, ALERT_ALARM):
            self.game.step(ACTION_WAIT, SECURITY_RAISE_ALERT)
            self.assertEqual(self.game.alert_level, expected)

    def test_lower_goes_down_one_level_and_stops_at_calm(self):
        self.game.step(ACTION_WAIT, SECURITY_RAISE_ALERT)
        self.game.step(ACTION_WAIT, SECURITY_RAISE_ALERT)
        for expected in (ALERT_SUSPICIOUS, ALERT_CALM, ALERT_CALM):
            self.game.step(ACTION_WAIT, SECURITY_LOWER_ALERT)
            self.assertEqual(self.game.alert_level, expected)


class TestLockDoorAction(unittest.TestCase):
    def setUp(self):
        self.game = Game(seed=5)
        vault = self.game.vault
        self.door = vault.locked_door_positions()[0]
        vault.unlock_door(*self.door)            # the thief "opened" it
        self.far_tile = (1, 1)

    def test_lock_door_closes_an_open_door_again(self):
        self.game.last_known_pos = self.far_tile
        self.game.step(ACTION_WAIT, SECURITY_LOCK_DOOR)
        self.assertTrue(self.game.vault.is_locked_door(*self.door))
        self.assertIn(self.door, self.game.vault.locked_door_positions())

    def test_nothing_happens_if_the_thief_was_never_seen(self):
        self.game.last_known_pos = None
        self.game.step(ACTION_WAIT, SECURITY_LOCK_DOOR)
        self.assertFalse(self.game.vault.is_locked_door(*self.door))

    def test_the_lock_opens_again_after_a_while(self):
        self.game.last_known_pos = self.far_tile
        self.game.step(ACTION_WAIT, SECURITY_LOCK_DOOR)
        for _ in range(DOOR_LOCK_TICKS - 2):
            self.game.step(ACTION_WAIT)
        self.assertTrue(self.game.vault.is_locked_door(*self.door))
        self.game.step(ACTION_WAIT)
        self.game.step(ACTION_WAIT)
        self.assertFalse(self.game.vault.is_locked_door(*self.door))
        self.assertNotIn(self.door, self.game.vault.locked_door_positions())
        self.assertEqual(self.game.relocked_doors, {})

    def _lock_and_wait_for_the_door_to_reopen(self):
        self.game.last_known_pos = self.far_tile
        self.game.step(ACTION_WAIT, SECURITY_LOCK_DOOR)
        for _ in range(DOOR_LOCK_TICKS):
            self.game.step(ACTION_WAIT)
        self.assertFalse(self.game.vault.is_locked_door(*self.door))

    def test_a_door_that_just_reopened_cannot_be_locked_again_at_once(self):
        self._lock_and_wait_for_the_door_to_reopen()
        self.game.last_known_pos = self.far_tile
        self.game.step(ACTION_WAIT, SECURITY_LOCK_DOOR)
        self.assertFalse(self.game.vault.is_locked_door(*self.door))     # no blinking

    def test_the_door_can_be_locked_again_after_the_cooldown(self):
        self._lock_and_wait_for_the_door_to_reopen()
        for _ in range(DOOR_COOLDOWN_TICKS):
            self.game.step(ACTION_WAIT)
        self.game.last_known_pos = self.far_tile
        self.game.step(ACTION_WAIT, SECURITY_LOCK_DOOR)
        self.assertTrue(self.game.vault.is_locked_door(*self.door))

    def test_the_cooldown_is_part_of_what_security_sees(self):
        from ai.security_state import get_open_door
        self.assertEqual(get_open_door(self.game), 1)
        self._lock_and_wait_for_the_door_to_reopen()
        self.assertEqual(get_open_door(self.game), 0)       # open, but cooling down
        for _ in range(DOOR_COOLDOWN_TICKS):
            self.game.step(ACTION_WAIT)
        self.assertEqual(get_open_door(self.game), 1)

    def test_a_new_game_clears_the_cooldowns(self):
        self._lock_and_wait_for_the_door_to_reopen()
        self.game.reset()
        self.assertEqual(self.game.door_cooldowns, {})

    def test_the_thief_cannot_pass_while_the_door_is_locked(self):
        self.game.last_known_pos = self.far_tile
        self.game.step(ACTION_WAIT, SECURITY_LOCK_DOOR)
        self.assertFalse(self.game.vault.is_walkable(*self.door))

    def test_a_new_game_starts_with_no_relocked_doors(self):
        self.game.last_known_pos = self.far_tile
        self.game.step(ACTION_WAIT, SECURITY_LOCK_DOOR)
        self.game.reset()
        self.assertEqual(self.game.relocked_doors, {})

    def test_a_door_with_someone_in_it_is_not_locked(self):
        self.game.last_known_pos = self.far_tile
        self.game.thief.x, self.game.thief.y = self.door
        self.game._lock_a_door()
        self.assertFalse(self.game.vault.is_locked_door(*self.door))


class TestSendGuardAction(unittest.TestCase):
    def setUp(self):
        self.game = Game(seed=5)

    def test_send_guard_makes_the_closest_patrolling_guard_chase(self):
        spot = self.game.thief.position
        self.game.last_known_pos = spot
        self.game.step(ACTION_WAIT, SECURITY_SEND_GUARD)
        chasing = [g for g in self.game.security.guards if g.mode == MODE_CHASE]
        self.assertEqual(len(chasing), 1)
        self.assertEqual(chasing[0].target, spot)

    def test_the_sent_guard_is_the_closest_one(self):
        spot = self.game.thief.position
        self.game.last_known_pos = spot
        guards = self.game.security.guards
        closest = min(guards, key=lambda g: abs(g.x - spot[0]) + abs(g.y - spot[1]))
        self.game._send_a_guard()
        self.assertIs([g for g in guards if g.mode == MODE_CHASE][0], closest)

    def test_nothing_happens_if_the_thief_was_never_seen(self):
        self.game.last_known_pos = None
        self.game.step(ACTION_WAIT, SECURITY_SEND_GUARD)
        self.assertTrue(all(g.mode == MODE_PATROL
                            for g in self.game.security.guards))

    def test_a_busy_guard_is_not_sent_twice(self):
        self.game.last_known_pos = self.game.thief.position
        for guard in self.game.security.guards:
            guard.mode = MODE_CHASE
            guard.target = (1, 1)
        self.game._send_a_guard()
        self.assertTrue(all(g.target == (1, 1) for g in self.game.security.guards))


class TestActionNames(unittest.TestCase):
    def test_every_action_has_a_name(self):
        self.assertEqual(len(SECURITY_ACTION_NAMES), 5)
        self.assertEqual(SECURITY_ACTION_NAMES[SECURITY_LOCK_DOOR], "LOCK DOOR")
        self.assertEqual(SECURITY_ACTION_NAMES[SECURITY_SEND_GUARD], "SEND GUARD")


if __name__ == "__main__":
    unittest.main()
