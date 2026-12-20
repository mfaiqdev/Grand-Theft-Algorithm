"""
Tests for the Trap Detector (algorithms/trap_detector.py).

Run from the project folder with:
    python -m unittest discover -s tests -v

The most important test here is the BRUTE-FORCE check.  On a small map it
tries every possible sequence of moves with the REAL game (Game.step()) to
find out whether the heist can still be won, and compares that answer with
the Trap Detector for hundreds of situations.  The energy levels are chosen
around the point where winning becomes impossible, so both answers (win and
lose) are tested many times.  If the detector ever disagrees with the real
game rules, a test fails.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from environment.game import (
    Game, ACTION_NAMES, ACTION_VECTORS, ACTION_WAIT, ACTION_UP, ACTION_DOWN,
    ACTION_LEFT, ACTION_RIGHT, STATUS_PLAYING, STATUS_WON,
    MOVE_ENERGY_COST, WAIT_ENERGY_COST,
)
from environment.vault import Vault, ITEM_ENERGY, ITEM_KEY
from algorithms.grid_graph import GridGraph
from algorithms.trap_detector import (
    GameTrapDetector, TrapDetector, SAFE, TRAP, BLOCKED, WIN,
)

# A small heist: key (K) on the left, locked door (D), loot (L, G) on the right,
# exit (E) back on the left.  The second version has no energy cell (+).
SMALL_WITH_CELL = [
    "#########",
    "#K..#.L.#",
    "#...D...#",
    "#+..#..G#",
    "#E.S#...#",
    "#########",
]
SMALL_NO_CELL = [row.replace("+", ".") for row in SMALL_WITH_CELL]


class RealGameOracle:
    """
    Answers 'can the thief still win?' by brute force with the real game:
    it tries every move (except bumping walls, which only wastes energy)
    and remembers situations it has already solved.
    """

    def __init__(self, layout):
        self.layout = layout
        self.memo = {}

    def can_win(self, position, energy):
        game = Game(with_security=False)
        game.vault = Vault(self.layout)
        game.security.vault = game.vault
        game.thief.x, game.thief.y = position
        game.thief.energy = energy
        return self._solve(game)

    def after_action(self, position, energy, action):
        """What really happens after one action: 'win', 'trap', 'safe' or 'blocked'."""
        game = Game(with_security=False)
        game.vault = Vault(self.layout)
        game.security.vault = game.vault
        game.thief.x, game.thief.y = position
        game.thief.energy = energy
        doors_before = len(game.vault.locked_doors)
        game.step(action)
        if action != ACTION_WAIT and game.thief.position == position \
                and len(game.vault.locked_doors) == doors_before:
            return BLOCKED
        if game.status == STATUS_WON:
            return WIN
        if game.status != STATUS_PLAYING:
            return TRAP
        return SAFE if self._solve(game) else TRAP

    def _solve(self, game):
        thief = game.thief
        key = (thief.position, round(thief.energy, 4), thief.has_key, thief.loot_count,
               tuple(sorted(game.vault.items.items())), tuple(sorted(game.vault.locked_doors)))
        if key in self.memo:
            return self.memo[key]
        saved = self._save(game)
        result = False
        for action in (ACTION_UP, ACTION_DOWN, ACTION_LEFT, ACTION_RIGHT):
            dx, dy = ACTION_VECTORS[action]
            x, y = thief.x + dx, thief.y + dy
            if not (game.vault.is_walkable(x, y)
                    or (game.vault.is_locked_door(x, y) and thief.has_key)):
                continue
            game.step(action)
            if game.status == STATUS_WON or (game.status == STATUS_PLAYING and self._solve(game)):
                result = True
            self._restore(game, saved)
            if result:
                break
        self.memo[key] = result
        return result

    @staticmethod
    def _save(game):
        t = game.thief
        return (t.x, t.y, t.energy, t.has_key, t.loot_count, t.loot_value,
                dict(game.vault.items), set(game.vault.locked_doors),
                [row[:] for row in game.vault.grid], game.status)

    @staticmethod
    def _restore(game, saved):
        t = game.thief
        t.x, t.y, t.energy, t.has_key, t.loot_count, t.loot_value = saved[:6]
        game.vault.items = dict(saved[6])
        game.vault.locked_doors = set(saved[7])
        game.vault.grid = [row[:] for row in saved[8]]
        game.status = saved[9]


def empty_tiles(vault):
    return sorted(t for t in GridGraph(vault).nodes if t not in vault.items)


class TestAgainstTheRealGame(unittest.TestCase):
    def check_layout(self, layout, energies):
        vault = Vault(layout)
        detector = TrapDetector(vault)
        oracle = RealGameOracle(layout)
        outcomes = set()
        for energy in energies:
            for tile in empty_tiles(vault):
                expected = oracle.can_win(tile, energy)
                outcomes.add(expected)
                self.assertEqual(detector.can_finish(tile, energy), expected,
                                 "tile " + str(tile) + ", energy " + str(energy))
        self.assertEqual(outcomes, {True, False}, "the test must cover wins AND losses")

    def test_can_finish_matches_the_real_game_without_energy_cells(self):
        self.check_layout(SMALL_NO_CELL, [round(7.0 + 0.1 * i, 1) for i in range(20)])

    def test_can_finish_matches_the_real_game_with_an_energy_cell(self):
        self.check_layout(SMALL_WITH_CELL, [0.3, 0.6, 1.0, 2.0, 3.0, 5.0, 8.0])

    def test_every_move_verdict_matches_the_real_game(self):
        vault = Vault(SMALL_NO_CELL)
        detector = TrapDetector(vault)
        oracle = RealGameOracle(SMALL_NO_CELL)
        seen = set()
        for energy in (7.2, 7.6, 8.0, 8.4, 9.0, 12.0):
            for tile in empty_tiles(vault):
                verdicts = detector.check_moves(tile, energy)
                for action in (ACTION_WAIT, ACTION_UP, ACTION_DOWN, ACTION_LEFT, ACTION_RIGHT):
                    expected = oracle.after_action(tile, energy, action)
                    seen.add(expected)
                    self.assertEqual(verdicts[ACTION_NAMES[action]], expected,
                                     str((tile, energy, ACTION_NAMES[action])))
        self.assertTrue({SAFE, TRAP, BLOCKED} <= seen)


class TestOnTheRealLevel(unittest.TestCase):
    def setUp(self):
        self.vault = Vault()
        self.detector = TrapDetector(self.vault)

    def test_finds_the_full_heist_plan_from_the_start(self):
        plan = self.detector.find_plan(self.vault.start, 100.0)
        self.assertEqual([step.action for step in plan], ["key", "unlock", "loot", "exit"])
        self.assertEqual(plan[0].target, (2, 2))
        self.assertEqual(plan[0].steps, 15)
        self.assertAlmostEqual(plan[0].energy_left, 100.0 - 15 * MOVE_ENERGY_COST)
        self.assertEqual(plan[1].target, (22, 6))
        self.assertEqual(plan[-1].target, self.vault.exit_pos)

    def test_full_energy_is_never_a_trap(self):
        traps = self.detector.trap_tiles(100.0, reachable_from=self.vault.start)
        self.assertEqual(traps, set())

    def test_unreachable_vault_is_not_reported_when_reachable_from_is_given(self):
        everywhere = self.detector.trap_tiles(100.0)
        reachable = self.detector.trap_tiles(100.0, reachable_from=self.vault.start)
        self.assertIn((20, 3), everywhere)        # inside the locked vault, no way out
        self.assertNotIn((20, 3), reachable)      # ...but the thief cannot get there yet

    def test_once_the_energy_cells_are_gone_low_energy_is_a_trap(self):
        no_cells = {t: k for t, k in self.vault.items.items() if k != ITEM_ENERGY}
        self.assertTrue(self.detector.can_finish(self.vault.start, 12.0))
        self.assertFalse(self.detector.can_finish(self.vault.start, 12.0, items=no_cells))
        moves = self.detector.check_moves(self.vault.start, 12.0, items=no_cells)
        self.assertEqual(set(moves.values()), {TRAP})

    def test_more_energy_never_makes_things_worse(self):
        previous = None
        for energy in (3, 5, 8, 12, 20, 40):
            traps = self.detector.trap_tiles(float(energy), reachable_from=self.vault.start)
            if previous is not None:
                self.assertLessEqual(traps, previous)
            previous = traps

    def test_walls_and_a_locked_door_without_key_are_blocked(self):
        moves = self.detector.check_moves((22, 7), 100.0)          # just below the vault door
        self.assertEqual(moves["UP"], BLOCKED)                      # locked, no key
        with_key = self.detector.check_moves((22, 7), 100.0, has_key=True,
                                             items={t: k for t, k in self.vault.items.items()
                                                    if k != ITEM_KEY})
        self.assertEqual(with_key["UP"], SAFE)                      # bumping unlocks it
        self.assertEqual(self.detector.check_moves((1, 1), 100.0)["UP"], BLOCKED)   # a wall

    def test_stepping_onto_the_exit_with_loot_is_a_win(self):
        moves = self.detector.check_moves((25, 14), 50.0, loot_count=1)
        self.assertEqual(moves["RIGHT"], WIN)

    def test_waiting_with_almost_no_energy_is_a_trap(self):
        moves = self.detector.check_moves((2, 13), WAIT_ENERGY_COST / 2)
        self.assertEqual(moves["WAIT"], TRAP)


def state_without_cells(energy):
    """The demo game's starting state, with less energy and no energy cells."""
    state = Game(with_security=False).get_state()
    state["thief"]["energy"] = energy
    state["items"] = {tile: kind for tile, kind in state["items"].items() if kind != ITEM_ENERGY}
    return state


class TestGameTrapDetector(unittest.TestCase):
    """The easy version that works straight from game.get_state()."""

    def test_agrees_with_the_detector_at_the_start(self):
        game = Game(with_security=False)
        expected = TrapDetector(game.vault).check_moves(game.thief.position, game.thief.energy)
        self.assertEqual(GameTrapDetector().check(game.get_state()), expected)

    def test_builds_only_one_detector_per_vault(self):
        traps = GameTrapDetector()
        state = Game(with_security=False).get_state()
        traps.check(state)
        traps.check(state)
        self.assertIs(traps.detector_for(None), traps.detector_for(None))
        self.assertEqual(len(traps._detectors), 1)

    def test_safe_actions_leave_out_the_trap_moves(self):
        # 26 energy, no cells: toward the key is safe, away from it is a trap.
        traps = GameTrapDetector()
        state = state_without_cells(26.0)
        self.assertEqual(traps.check(state)["DOWN"], TRAP)
        self.assertEqual(traps.safe_actions(state), [ACTION_WAIT, ACTION_UP, ACTION_RIGHT])

    def test_when_the_heist_is_lost_every_unblocked_move_is_allowed(self):
        traps = GameTrapDetector()
        state = state_without_cells(5.0)
        self.assertFalse(traps.can_finish(state))
        self.assertEqual(traps.safe_actions(state),
                         [ACTION_WAIT, ACTION_UP, ACTION_DOWN, ACTION_LEFT, ACTION_RIGHT])

    def test_report_explains_the_trap_moves(self):
        report = GameTrapDetector().report(state_without_cells(26.0))
        self.assertTrue(report.winnable)
        self.assertEqual(report.trap_moves, ["DOWN", "LEFT"])
        self.assertTrue(report.lines[0].startswith("Heist still winnable"))
        self.assertIn("Avoid DOWN and LEFT", report.lines[-1])

    def test_report_says_when_the_heist_is_lost(self):
        report = GameTrapDetector().report(state_without_cells(5.0))
        self.assertFalse(report.winnable)
        self.assertTrue(report.lines[0].startswith("Heist LOST"))

    def test_follows_a_generated_game_after_a_door_is_opened(self):
        game = Game(with_security=False, seed=5)            # a vault with two locked doors
        self.assertEqual(len(game.vault.locked_door_positions()), 2)
        door = game.vault.locked_door_positions()[0]
        key = next(tile for tile, kind in game.vault.items.items() if kind == ITEM_KEY)
        game.vault.take_item(*key)
        game.thief.has_key = True
        for action, (dx, dy) in ACTION_VECTORS.items():      # stand next to the door
            side = (door[0] - dx, door[1] - dy)
            if action != ACTION_WAIT and game.vault.is_walkable(*side):
                game.thief.x, game.thief.y = side
                game.step(action)                            # bump: unlocks it
                break
        self.assertFalse(game.vault.is_locked_door(*door))
        state = game.get_state()
        fresh = TrapDetector(game.vault)                     # built from the game as it is now
        for energy in (2.0, 6.0, 12.0, 40.0):
            state["thief"]["energy"] = energy
            expected = fresh.can_finish(game.thief.position, energy, False,
                                        game.thief.loot_count, dict(game.vault.items))
            self.assertEqual(GameTrapDetector().can_finish(state), expected, energy)


if __name__ == "__main__":
    unittest.main()
