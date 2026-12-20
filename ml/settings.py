"""settings.py - Folders and numbers shared by the learned-heuristic scripts."""

import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(PROJECT_ROOT, "ml", "data")          # not stored in Git
MODEL_DIR = os.path.join(PROJECT_ROOT, "ml", "models")
REPORT_DIR = os.path.join(PROJECT_ROOT, "ml", "reports")

DATASET_FILE = "risk_dataset.csv.gz"
MANIFEST_FILE = "seed_manifest.json"
FOREST_FILE = "random_forest.joblib"
LINEAR_FILE = "linear_regression.joblib"
INFO_FILE = "model_info.json"

# The prediction target: is the thief seen or caught within this many game
# ticks, counting the tick in which the tile is entered?
HORIZON = 5

DEFAULT_VAULTS = 600             # seeds 0 .. 599
DEFAULT_EPISODES_PER_VAULT = 10
