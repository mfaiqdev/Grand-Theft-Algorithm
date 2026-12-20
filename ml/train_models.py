"""
train_models.py - Fit the two models on the TRAINING vaults.

    python -m ml.train_models

    1. Linear Regression (the baseline), with scaled features
    2. Random Forest Regressor: a few settings are tried and the one with the
       lowest error on the VALIDATION vaults is kept

The model with the lower validation error becomes the selected model.  The test
vaults are never opened here.
"""

import argparse
import json
import os
import time

import joblib
import numpy as np
import sklearn
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from environment.seeds import SPLIT_TRAIN, SPLIT_VALIDATION
from ml.dataset import load_split
from ml.features import FEATURE_NAMES
from ml import settings

RANDOM_STATE = 42
# (max_depth, min_samples_leaf) settings tried for the forest
FOREST_CHOICES = [(10, 50), (14, 50), (14, 150), (18, 25)]
TREES = 60


def mean_squared_error(model, X, y):
    """For 0/1 labels this is also called the Brier score. Lower is better."""
    return float(np.mean((np.clip(model.predict(X), 0, 1) - y) ** 2))


def train(data_dir=settings.DATA_DIR, model_dir=settings.MODEL_DIR,
          forest_choices=FOREST_CHOICES, trees=TREES):
    X_train, y_train, train_seeds = load_split(SPLIT_TRAIN, data_dir)
    X_val, y_val, val_seeds = load_split(SPLIT_VALIDATION, data_dir)
    print(f"Training rows {len(y_train)}, validation rows {len(y_val)}")

    linear = make_pipeline(StandardScaler(), LinearRegression())
    linear.fit(X_train, y_train)
    linear_error = mean_squared_error(linear, X_val, y_val)
    print(f"Linear Regression             validation MSE {linear_error:.5f}")

    tried = []
    forest, forest_error = None, None
    for depth, leaf in forest_choices:
        started = time.time()
        candidate = RandomForestRegressor(
            n_estimators=trees, max_depth=depth, min_samples_leaf=leaf,
            max_features=0.5, n_jobs=-1, random_state=RANDOM_STATE)
        candidate.fit(X_train, y_train)
        error = mean_squared_error(candidate, X_val, y_val)
        print(f"Random Forest depth={depth:<2} leaf={leaf:<4} validation MSE {error:.5f}"
              f"   ({time.time() - started:.1f} s)")
        tried.append({"max_depth": depth, "min_samples_leaf": leaf, "validation_mse": error})
        if forest_error is None or error < forest_error:
            forest, forest_error, best = candidate, error, tried[-1]

    os.makedirs(model_dir, exist_ok=True)
    joblib.dump(forest, os.path.join(model_dir, settings.FOREST_FILE), compress=3)
    joblib.dump(linear, os.path.join(model_dir, settings.LINEAR_FILE), compress=3)

    info = {
        "selected_model": "random_forest" if forest_error < linear_error
        else "linear_regression",
        "selection_rule": "lowest mean squared error on the validation vaults",
        "validation_mse": {"random_forest": forest_error, "linear_regression": linear_error},
        "random_forest_settings": dict(best, n_estimators=trees, max_features=0.5),
        "random_forest_tried": tried,
        "random_state": RANDOM_STATE,
        "horizon": settings.HORIZON,
        "features": FEATURE_NAMES,
        "train_rows": len(y_train),
        "train_base_rate": float(y_train.mean()),
        "train_seeds": sorted(int(s) for s in set(train_seeds)),
        "validation_seeds": sorted(int(s) for s in set(val_seeds)),
        "scikit_learn_version": sklearn.__version__,
    }
    with open(os.path.join(model_dir, settings.INFO_FILE), "w") as file:
        json.dump(info, file, indent=1)
    print("Selected model:", info["selected_model"])
    print("Models saved in", model_dir)
    return info


def main():
    parser = argparse.ArgumentParser(description="Train the tile-risk models.")
    parser.add_argument("--data", default=settings.DATA_DIR)
    parser.add_argument("--models", default=settings.MODEL_DIR)
    options = parser.parse_args()
    train(options.data, options.models)


if __name__ == "__main__":
    main()
