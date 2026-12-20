"""Tests for the seeded procedural vault generator and its validator."""

import copy
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from environment.game import Game, ACTION_UP, ACTION_DOWN, ACTION_LEFT, ACTION_RIGHT, STATUS_WON
from environment.seeds import (
    seeds_for_split, split_of_seed, SPLITS, SPLIT_TRAIN, SPLIT_VALIDATION, SPLIT_TEST,
)
from environment.vault import Vault, LEVEL_LAYOUT, ITEM_KEY, ITEM_GEM, ITEM_ENERGY
from environment.vault_generator import (
    VaultGenerationError, generate_vault, generate_vault_data, MAP_WIDTH, MAP_HEIGHT,
)
from environment.vault_validator import find_problems, find_solution

SAMPLE_SEEDS = range(300)

ACTION_FOR_STEP = {(0, -1): ACTION_UP, (0, 1): ACTION_DOWN,
                   (-1, 0): ACTION_LEFT, (1, 0): ACTION_RIGHT}

SMALL_LAYOUT = [
    "#########",
    "#S..#...#",
    "#.K.D.G.#",
    "#...#..E#",
    "#########",
]


def small_vault(layout=SMALL_LAYOUT):
    return Vault(layout, restricted_zones=[], guard_routes=[], camera_setups=[])


def everything(vault):
    """All the data that describes a vault."""
    return (vault.grid, vault.items, vault.start, vault.exit_pos, vault.locked_doors,
            vault.restricted_zones, vault.guard_routes, vault.camera_setups)


class TestReproducibility(unittest.TestCase):
    def test_same_seed_gives_the_same_vault(self):
        for seed in (0, 101, 202, 999_999):
            self.assertEqual(everything(Vault(seed=seed)), everything(Vault(seed=seed)))

    def test_different_seeds_give_different_layouts(self):
        layouts = {str(Vault(seed=seed).grid) for seed in SAMPLE_SEEDS}
        self.assertEqual(len(layouts), len(SAMPLE_SEEDS))

    def test_security_and_items_vary_between_seeds(self):
        vaults = [Vault(seed=seed) for seed in range(50)]
        for read in (lambda v: v.guard_routes, lambda v: v.camera_setups,
                     lambda v: v.start, lambda v: v.exit_pos, lambda v: v.items,
                     lambda v: v.restricted_zones, lambda v: sorted(v.locked_doors)):
            self.assertGreater(len({str(read(v)) for v in vaults}), 20)

    def test_global_random_state_is_not_touched(self):
        random.seed(5)
        expected = random.random()
        random.seed(5)
        Vault(seed=101)
        generate_vault()
        self.assertEqual(random.random(), expected)

    def test_random_vault_can_be_rebuilt_from_its_seed(self):
        vault = generate_vault()
        self.assertIsNotNone(vault.seed)
        self.assertEqual(everything(vault), everything(Vault(seed=vault.seed)))

    def test_bad_seeds_are_refused(self):
        for seed in (-1, 1.5, "101"):
            with self.assertRaises(ValueError):
                Vault(seed=seed)

    def test_layout_and_seed_together_are_refused(self):
        with self.assertRaises(ValueError):
            Vault(LEVEL_LAYOUT, seed=1)

    def test_generation_gives_up_with_a_clear_error(self):
        with self.assertRaises(VaultGenerationError):
            generate_vault_data(1, max_attempts=0)


class TestGeneratedVaults(unittest.TestCase):
    def test_every_sample_vault_passes_validation(self):
        for seed in SAMPLE_SEEDS:
            vault = Vault(seed=seed)
            self.assertEqual(find_problems(vault), [], "seed " + str(seed))
            self.assertEqual((vault.width, vault.height), (MAP_WIDTH, MAP_HEIGHT))
            kinds = list(vault.items.values())
            self.assertIn(ITEM_KEY, kinds)
            self.assertIn(ITEM_GEM, kinds)
            self.assertIn(ITEM_ENERGY, kinds)
            self.assertTrue(vault.locked_doors)
            self.assertGreaterEqual(len(vault.guard_routes), 2)
            self.assertGreaterEqual(len(vault.camera_setups), 2)

    def test_game_class_initialises_generated_vaults(self):
        for seed in range(30):
            game = Game(seed=seed)
            self.assertEqual(game.thief.position, game.vault.start)
            self.assertEqual(len(game.security.guards), len(game.vault.guard_routes))
            self.assertEqual(len(game.security.cameras), len(game.vault.camera_setups))
            self.assertEqual(game.get_state()["seed"], seed)
            for guard in game.security.guards:
                self.assertTrue(all(game.vault.is_walkable(*t) for t in guard.route))

    def test_missions_can_really_be_played_to_the_end(self):
        """Follow the validator's solution through the real game rules."""
        for seed in range(100):
            game = Game(with_security=False, seed=seed)
            solution = find_solution(game.vault)
            for here, there in zip(solution, solution[1:]):
                if here == there:               # "open the door" move
                    continue
                step = (there[0] - here[0], there[1] - here[1])
                game.step(ACTION_FOR_STEP[step])
                if game.thief.position != there:     # it was a locked door
                    game.step(ACTION_FOR_STEP[step])
                if game.is_over():
                    break
            self.assertEqual(game.status, STATUS_WON, "seed " + str(seed))

    def test_guards_and_cameras_run_on_generated_vaults(self):
        for seed in range(15):
            game = Game(seed=seed)
            for _ in range(150):
                game.step(0)
                for guard in game.security.guards:
                    self.assertTrue(game.vault.is_walkable(*guard.position))

    def test_reset_rebuilds_the_same_or_a_new_seed(self):
        game = Game(seed=101)
        first = copy.deepcopy(everything(game.vault))
        game.vault.items.clear()
        game.reset()
        self.assertEqual(everything(game.vault), first)
        game.reset(seed=202)
        self.assertEqual(game.vault.seed, 202)
        self.assertEqual(everything(game.vault), everything(Vault(seed=202)))


class TestFixedVault(unittest.TestCase):
    def test_default_vault_is_still_the_demo_map(self):
        vault = Vault()
        self.assertIsNone(vault.seed)
        self.assertEqual(vault.start, (2, 13))
        self.assertEqual(vault.exit_pos, (26, 14))
        self.assertEqual(len(vault.guard_routes), 2)
        self.assertEqual(len(vault.camera_setups), 3)
        self.assertIsNotNone(find_solution(vault))
        self.assertIsNone(Game().vault.seed)


class TestValidator(unittest.TestCase):
    def test_key_opens_the_door(self):
        self.assertIsNotNone(find_solution(small_vault()))

    def test_key_behind_the_locked_door_is_unsolvable(self):
        layout = ["#########", "#S..#...#", "#...DKG.#", "#...#..E#", "#########"]
        vault = small_vault(layout)
        self.assertIsNone(find_solution(vault))
        self.assertIn("no key can be reached", find_problems(vault))

    def test_one_key_cannot_open_two_doors_in_a_row(self):
        layout = ["###########", "#SK.D.D.GE#", "###########"]
        self.assertIsNone(find_solution(small_vault(layout)))

    def test_missing_things_are_reported(self):
        layout = ["#####", "#S..#", "#####"]
        problems = find_problems(small_vault(layout))
        for word in ("exit", "key", "loot", "locked door"):
            self.assertTrue(any(word in p for p in problems), word)

    def test_cut_off_area_is_reported(self):
        layout = ["#########", "#S.K#.#.#", "#...D.G##", "#...#..E#", "#########"]
        self.assertIn("some floor tiles are cut off from the rest of the map",
                      find_problems(small_vault(layout)))

    def test_bad_guard_route_and_camera_are_reported(self):
        vault = small_vault()
        vault.guard_routes = [[(1, 1), (6, 1)]]                 # through a wall
        vault.camera_setups = [{"x": 0, "y": 0, "directions": ["down"]}]
        problems = find_problems(vault)
        self.assertTrue(any("guard route" in p for p in problems))
        self.assertTrue(any("camera" in p for p in problems))


class TestSeedSplits(unittest.TestCase):
    def test_proportions_are_70_15_15(self):
        counts = {split: 0 for split in SPLITS}
        for seed in range(1000):
            counts[split_of_seed(seed)] += 1
        self.assertEqual(counts, {SPLIT_TRAIN: 700, SPLIT_VALIDATION: 150, SPLIT_TEST: 150})

    def test_splits_never_share_a_seed(self):
        groups = [set(seeds_for_split(split, 100)) for split in SPLITS]
        self.assertFalse(groups[0] & groups[1] or groups[0] & groups[2] or groups[1] & groups[2])


if __name__ == "__main__":
    unittest.main()
