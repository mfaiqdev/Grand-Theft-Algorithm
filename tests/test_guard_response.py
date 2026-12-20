"""
test_guard_response.py - An alarm never goes unanswered.

When a camera spots the thief, a guard must really arrive at that spot, even a
guard that starts far away, and a thief who just stands there must be caught.
"""

import unittest

from environment.game import Game, ACTION_WAIT, STATUS_PLAYING, STATUS_CAUGHT
from environment.security import (
    Guard, SecuritySystem, MODE_CHASE, MODE_PATROL, GUARD_RESPONSE_RADIUS,
)
from environment.seeds import seeds_for_split
from environment.vault import Vault

LONG_CORRIDOR = ["#" * 42, "#" + "." * 40 + "#", "#" * 42]
NOBODY = (99, 99)                 # a thief that no guard can see
ALARM = 2


def corridor_vault(route):
    return Vault(LONG_CORRIDOR, restricted_zones=[], guard_routes=[route], camera_setups=[])


class TestFarGuardsRespond(unittest.TestCase):
    def test_a_guard_beyond_the_response_radius_is_still_sent(self):
        last_seen = (40, 1)
        vault = corridor_vault([(1, 1), (3, 1)])
        security = SecuritySystem(vault)
        guard = security.guards[0]
        self.assertGreater(abs(guard.x - last_seen[0]), GUARD_RESPONSE_RADIUS)
        security.update(vault, NOBODY, ALARM, last_seen)
        self.assertEqual(guard.mode, MODE_CHASE)
        self.assertEqual(guard.target, last_seen)

    def test_nobody_is_sent_when_the_alert_is_calm(self):
        vault = corridor_vault([(1, 1), (3, 1)])
        security = SecuritySystem(vault)
        security.update(vault, NOBODY, 0, None)
        self.assertEqual(security.guards[0].mode, MODE_PATROL)

    def test_only_one_guard_is_pulled_in_when_nobody_is_close(self):
        vault = Vault(LONG_CORRIDOR, restricted_zones=[],
                      guard_routes=[[(1, 1), (3, 1)], [(2, 1), (4, 1)]], camera_setups=[])
        security = SecuritySystem(vault)
        security.update(vault, NOBODY, ALARM, (40, 1))
        chasing = [g for g in security.guards if g.mode == MODE_CHASE]
        self.assertEqual(len(chasing), 1)


class TestGuardsFinishTheWalk(unittest.TestCase):
    def test_a_far_guard_is_not_sent_home_half_way(self):
        vault = corridor_vault([(1, 1), (3, 1)])
        guard = Guard([(1, 1), (3, 1)])
        guard.send_to((40, 1))
        for _ in range(200):
            guard.update(vault, NOBODY, ALARM, (40, 1))
            if guard.position == (40, 1):
                break
        self.assertEqual(guard.position, (40, 1))

    def test_it_still_gives_up_after_waiting_at_the_spot(self):
        vault = corridor_vault([(1, 1), (3, 1)])
        guard = Guard([(1, 1), (3, 1)])
        guard.send_to((12, 1))
        for _ in range(300):
            guard.update(vault, NOBODY, 0, None)       # the alert has died down
        self.assertNotEqual(guard.mode, MODE_CHASE)


class TestStandingInACameraGetsYouCaught(unittest.TestCase):
    def test_a_thief_who_stays_in_a_cameras_view_is_caught(self):
        tested = 0
        for seed in seeds_for_split("test", 12):
            game = Game(seed=seed)
            for door in list(game.vault.locked_doors):      # as if the thief had opened them
                game.vault.unlock_door(*door)
            game.security.refresh_views(game.vault)
            spot = next((tile for camera in game.security.cameras
                         for tile in sorted(camera.visible_tiles)
                         if game.vault.is_walkable(*tile)), None)
            if spot is None:
                continue
            tested += 1
            game.thief.x, game.thief.y = spot
            for _ in range(300):
                game.step(ACTION_WAIT)
                if game.status != STATUS_PLAYING:
                    break
            self.assertEqual(game.status, STATUS_CAUGHT, "seed " + str(seed))
        self.assertGreater(tested, 5)


if __name__ == "__main__":
    unittest.main()
