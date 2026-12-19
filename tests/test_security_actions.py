"""Tests for the actions the security side can take."""

import unittest

from environment.game import (
    Game, ACTION_WAIT, ALERT_CALM, ALERT_SUSPICIOUS, ALERT_ALARM,
    SECURITY_WAIT, SECURITY_RAISE_ALERT, SECURITY_LOWER_ALERT,
)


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


if __name__ == "__main__":
    unittest.main()
