"""Tests for the learned heuristic: data, training, saved models, predictions."""

import contextlib
import csv
import gzip
import io
import json
import math
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from algorithms import astar, greedy
from algorithms.grid_graph import GridGraph
from algorithms.search_core import run_search
from environment.game import Game, ACTION_WAIT
from environment.seeds import split_of_seed, SPLITS
from environment.vault import Vault
from ml import settings
from ml.dataset import load_split
from ml.evaluate_models import evaluate
from ml.features import FeatureExtractor, FEATURE_NAMES
from ml.generate_dataset import generate, run_episode, COLUMNS
from ml.predictor import load_model
from ml.train_models import train


def silently(function, *args, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()):
        return function(*args, **kwargs)


class TestFeaturesAndLabels(unittest.TestCase):
    def test_one_number_per_feature_name(self):
        game = Game(seed=101)
        numbers = FeatureExtractor(game).features_for(game.vault.start)
        self.assertEqual(len(numbers), len(FEATURE_NAMES))
        self.assertTrue(all(math.isfinite(n) for n in numbers))

    def test_no_position_or_seed_among_the_features(self):
        for banned in ("x", "y", "seed", "tick", "episode", "label"):
            self.assertNotIn(banned, FEATURE_NAMES)

    def test_features_do_not_change_the_game(self):
        plain, watched = Game(seed=7), Game(seed=7)
        extractor = FeatureExtractor(watched)
        for _ in range(80):
            extractor.refresh()
            extractor.features_for(watched.vault.start)
            plain.step(ACTION_WAIT)
            watched.step(ACTION_WAIT)
            self.assertEqual(plain.get_state(), watched.get_state())

    def test_camera_timing_feature_predicts_the_real_camera(self):
        game = Game(seed=3)
        column = FEATURE_NAMES.index("ticks_until_camera_view")
        extractor = FeatureExtractor(game)
        walkable = [(x, y) for y in range(16) for x in range(28)
                    if game.vault.is_walkable(x, y)]
        waits = {t: extractor.features_for(t)[column] for t in walkable}
        tile, wait = max(((t, w) for t, w in waits.items() if w < 99), key=lambda p: p[1])
        for tick in range(1, int(wait) + 1):
            game.security.update(game.vault, game.vault.start, 0, None)
            seen = any(tile in c.visible_tiles for c in game.security.cameras)
            self.assertEqual(seen, tick == wait)

    def test_episode_is_reproducible_and_labelled_0_or_1(self):
        rows, outcome = run_episode(5, 0)
        self.assertEqual((rows, outcome), run_episode(5, 0))
        self.assertTrue(rows)
        self.assertTrue(all(len(r) == len(COLUMNS) and r[-1] in (0, 1) for r in rows))
        self.assertIn(outcome, ("won", "caught", "exhausted", "timeout"))


class TestPipeline(unittest.TestCase):
    """A tiny but complete run: generate, train, evaluate, load, predict."""

    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        base = cls.folder.name
        cls.data, cls.models, cls.reports = (os.path.join(base, n) for n in
                                             ("data", "models", "reports"))
        cls.manifest = silently(generate, 40, 2, cls.data, processes=1)
        cls.info = silently(train, cls.data, cls.models, forest_choices=[(8, 20)], trees=10)
        cls.metrics = silently(evaluate, cls.data, cls.models, cls.reports)

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def test_splits_use_different_seeds(self):
        groups = [set(self.manifest["seeds"][split]) for split in SPLITS]
        self.assertEqual(sum(map(len, groups)), len(set().union(*groups)))
        for split in SPLITS:
            self.assertTrue(all(split_of_seed(s) == split for s in groups[SPLITS.index(split)]))
        test_seeds = set(load_split("test", self.data)[2])
        self.assertFalse(test_seeds & set(self.info["train_seeds"]))
        self.assertFalse(test_seeds & set(self.info["validation_seeds"]))

    def test_same_settings_give_the_same_file(self):
        again = os.path.join(self.folder.name, "again")
        silently(generate, 40, 2, again, processes=2)
        for name in (settings.DATASET_FILE, settings.MANIFEST_FILE):
            with open(os.path.join(self.data, name), "rb") as first, \
                    open(os.path.join(again, name), "rb") as second:
                self.assertEqual(first.read(), second.read())

    def test_outputs_exist(self):
        for name in ("metrics.json", "REPORT.md", "roc_curve.png", "calibration.png",
                     "metric_comparison.png", "feature_importance.png", "risk_map_example.png"):
            self.assertTrue(os.path.getsize(os.path.join(self.reports, name)) > 0, name)
        for name in ("random_forest", "linear_regression"):
            self.assertIn("roc_auc", self.metrics["test"][name])

    def test_both_models_load_and_predict(self):
        game = Game(seed=100_017)
        for name in ("random_forest", "linear_regression"):
            risks = load_model(name, self.models).risk_map(game)
            self.assertTrue(all(0.0 <= r <= 1.0 for r in risks.values()))


class TestCommittedModels(unittest.TestCase):
    """The trained models that are stored in the repository."""

    @classmethod
    def setUpClass(cls):
        cls.model = load_model()
        with open(os.path.join(settings.REPORT_DIR, "metrics.json")) as file:
            cls.metrics = json.load(file)

    def test_predictions_on_unseen_vaults(self):
        for seed in (None, 100_017, 100_018, 100_019):
            game = Game(seed=seed)
            risks = self.model.risk_map(game)
            self.assertEqual(len(risks), sum(game.vault.is_walkable(x, y)
                                             for y in range(16) for x in range(28)))
            self.assertTrue(all(math.isfinite(r) and 0 <= r <= 1 for r in risks.values()))
            self.assertGreater(max(risks.values()) - min(risks.values()), 0.3)

    def test_single_tile_matches_the_map(self):
        game = Game(seed=101)
        tile = game.vault.start
        self.assertAlmostEqual(self.model.tile_risk(game, tile),
                               self.model.risk_map(game)[tile])

    def test_walls_are_refused(self):
        with self.assertRaises(ValueError):
            self.model.tile_risk(Game(), (0, 0))

    def test_works_with_astar_extra_cost(self):
        game = Game()
        extra = self.model.extra_cost(game, weight=10)
        goal = game.vault.exit_pos
        path = astar.find_path(game.vault, game.vault.start, goal, extra_cost=extra)
        shortest = astar.find_path(game.vault, game.vault.start, goal)
        cost = lambda p: sum(1 + extra(t) for t in p[1:])
        self.assertLessEqual(cost(path), cost(shortest) + 1e-9)
        self.assertEqual((path[0], path[-1]), (game.vault.start, goal))

    def test_works_as_a_greedy_heuristic(self):
        game = Game(seed=101)
        risks = self.model.risk_map(game)
        goal = game.vault.exit_pos
        graph = GridGraph(game.vault)
        steps = greedy.search(
            graph, game.vault.start, goal,
            heuristic=lambda tile, g: greedy.manhattan(tile, g) + 10 * risks.get(tile, 0.0))
        self.assertEqual(run_search("Greedy", steps, graph).path[-1], goal)

    def test_reported_metrics_beat_the_constant_guess(self):
        test = self.metrics["test"]
        for name in ("random_forest", "linear_regression"):
            self.assertLess(test[name]["mse_brier"], test["constant_guess"]["mse_brier"])

    def test_committed_dataset_matches_its_manifest(self):
        with open(os.path.join(settings.DATA_DIR, settings.MANIFEST_FILE)) as file:
            manifest = json.load(file)
        with gzip.open(os.path.join(settings.DATA_DIR, settings.DATASET_FILE), "rt") as file:
            reader = csv.reader(file)
            self.assertEqual(next(reader), COLUMNS)
            self.assertEqual(sum(1 for _ in reader), sum(manifest["rows"].values()))
        seed = manifest["seeds"]["test"][0]
        self.assertEqual(Vault(seed=seed).seed, seed)


if __name__ == "__main__":
    unittest.main()
