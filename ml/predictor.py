"""
predictor.py - Load a trained risk model and ask it about tiles.

    from ml.predictor import load_model
    from algorithms import astar

    model = load_model()                      # the selected model
    risk = model.tile_risk(game, (5, 7))      # a number from 0 to 1
    risks = model.risk_map(game)              # {(x, y): risk} for every tile

    extra = model.extra_cost(game, weight=10)
    path = astar.find_path(game.vault, start, goal, extra_cost=extra)

"Risk" = estimated chance of being seen or caught within a few ticks of
entering the tile (see docs/LEARNED_HEURISTIC.md).  A risk map describes the
game as it is NOW; ask again after guards and cameras have moved.
"""

import json
import os

import joblib
import numpy as np

from ml.features import FeatureExtractor, FEATURE_NAMES
from ml import settings

MODEL_FILES = {
    "random_forest": settings.FOREST_FILE,
    "linear_regression": settings.LINEAR_FILE,
}


class RiskModel:
    def __init__(self, name, estimator):
        self.name = name
        self.estimator = estimator

    def predict(self, rows):
        """Risk for a table of feature rows, always between 0 and 1."""
        values = self.estimator.predict(np.asarray(rows, dtype=float))
        return np.clip(values, 0.0, 1.0)     # linear regression can overshoot

    def tile_risk(self, game, tile):
        """Risk of entering one walkable tile."""
        if not game.vault.is_walkable(*tile):
            raise ValueError(f"Tile {tile} is not walkable")
        return float(self.predict([FeatureExtractor(game).features_for(tile)])[0])

    def risk_map(self, game):
        """{tile: risk} for every walkable tile (one fast batch prediction)."""
        extractor = FeatureExtractor(game)
        tiles = [(x, y) for y in range(game.vault.height) for x in range(game.vault.width)
                 if game.vault.is_walkable(x, y)]
        risks = self.predict([extractor.features_for(tile) for tile in tiles])
        return {tile: float(risk) for tile, risk in zip(tiles, risks)}

    def extra_cost(self, game, weight=10.0):
        """
        A function for astar.find_path(..., extra_cost=...): every step costs
        1 + weight * risk.  The risks are worked out once, now.  Tiles that
        are not in the map (still locked doors) count as risk 0.
        """
        if weight < 0:
            raise ValueError("weight must not be negative")
        risks = self.risk_map(game)
        return lambda tile: weight * risks.get(tile, 0.0)


def read_model_info(model_dir=settings.MODEL_DIR):
    with open(os.path.join(model_dir, settings.INFO_FILE)) as file:
        return json.load(file)


def load_model(name=None, model_dir=settings.MODEL_DIR):
    """
    name   "random_forest", "linear_regression", or None for the model that
           was selected on the validation seeds.

    Only load model files you trust: loading a joblib file can run code.
    """
    info = read_model_info(model_dir)
    if name is None:
        name = info["selected_model"]
    if info["features"] != FEATURE_NAMES:
        raise ValueError("The saved model uses different features. Train it again: "
                         "python -m ml.train_models")
    estimator = joblib.load(os.path.join(model_dir, MODEL_FILES[name]))
    if name == "random_forest":
        estimator.n_jobs = 1                 # fastest for small requests
    return RiskModel(name, estimator)
