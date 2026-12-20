"""dataset.py - Read the dataset file back into NumPy arrays."""

import csv
import gzip
import os

import numpy as np

from environment.seeds import split_of_seed
from ml.features import FEATURE_NAMES
from ml import settings


def load_split(split, data_dir=settings.DATA_DIR):
    """
    The rows of one split as (X, y, seeds):
        X      one row per move, one column per feature
        y      the 0 / 1 labels
        seeds  the vault seed of every row
    """
    path = os.path.join(data_dir, settings.DATASET_FILE)
    if not os.path.exists(path):
        raise FileNotFoundError(
            path + " not found. Create it with: python -m ml.generate_dataset")
    features, labels, seeds = [], [], []
    with gzip.open(path, "rt", newline="") as file:
        for row in csv.DictReader(file):
            if row["split"] != split:
                continue
            seed = int(row["seed"])
            # Safety net against leakage: the seed must really belong here.
            if split_of_seed(seed) != split:
                raise ValueError(f"Seed {seed} is in the wrong split")
            features.append([float(row[name]) for name in FEATURE_NAMES])
            labels.append(float(row["label"]))
            seeds.append(seed)
    if not features:
        raise ValueError("The dataset has no rows for the split " + split)
    return np.array(features), np.array(labels), np.array(seeds)
