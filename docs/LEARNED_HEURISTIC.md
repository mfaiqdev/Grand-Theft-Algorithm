# Learned heuristic (tile risk)

A model that estimates how risky it is to enter a tile. It is separate from
Q-learning and the search algorithms were **not** changed.

## Target (label)

One row = one move of the thief into a tile.

`label = 1` if the thief is **seen by a camera or guard, or caught**, during the
next **5 game ticks**, counting the tick of the move itself. Otherwise `0`.
If the game ends before those 5 ticks are over and nothing happened, the answer
is unknown, so the row is dropped.

The models are regressors on this 0/1 label, so their output is an estimated
probability (clipped to 0 - 1).

## Features (18)

All are measured **before** the move, so nothing from the future leaks in. There
is no x/y position and no seed, so a map cannot be memorised. The list with a
description of each one is in `ml/features.py`: camera distance and view,
timing of the camera's sweep, guard distance (straight and walking), guard view
and facing, guards chasing and their targets, patrol routes, alert level, locked
doors, doorway, restricted zone, and open space around the tile.

## Data

`ml/generate_dataset.py` plays real games with `environment.Game`. A scripted
**simulation thief** (`ml/simulation_thief.py`) plays them: it mixes mission
play, wandering, careful and reckless behaviour, random moves and waits. It is a
data collection tool, not one of the project's AI agents.

| File | Contents |
|---|---|
| `ml/data/risk_dataset.csv.gz` | the dataset (about 2 MB) |
| `ml/data/seed_manifest.json` | settings, seeds per split, layout hashes, row counts, data hash |
| `ml/models/random_forest.joblib` | trained Random Forest |
| `ml/models/linear_regression.joblib` | trained baseline (scaling + Linear Regression) |
| `ml/models/model_info.json` | selected model, settings tried, seeds used |
| `ml/reports/` | `REPORT.md`, `metrics.json`, plots |

## Split by vault seed

`seed % 20`: 0-13 train (70 %), 14-16 validation (15 %), 17-19 test (15 %).
All games of one vault are in one split. Settings are chosen with validation
vaults; test vaults are only used by `evaluate_models.py`.

## Reproduce everything

```
pip install -r requirements.txt
python -m ml.generate_dataset      # 600 vaults x 10 games, about 4-5 min on 2 cores
python -m ml.train_models          # under a minute
python -m ml.evaluate_models       # a few seconds
```

Change the size with `--vaults` and `--episodes`. The same code and settings
give the same rows (compare `rows_sha256` in the manifest; the compressed file
itself can differ between computers with different compression libraries).
Running `train_models` or `evaluate_models` again overwrites the saved models and
reports.

## Results

See [`ml/reports/REPORT.md`](../ml/reports/REPORT.md), which is written by the
evaluation script from measured values.

## How to use the model

```python
from ml.predictor import load_model
from environment.game import Game

game = Game(seed=101)
model = load_model()                       # the selected model
# model = load_model("linear_regression")  # or the baseline

risk = model.tile_risk(game, game.vault.start)   # one tile, 0..1
risks = model.risk_map(game)                     # {(x, y): risk}
```

### With A* (already supported through `extra_cost`)

```python
from algorithms import astar

extra = model.extra_cost(game, weight=10)   # step cost = 1 + 10 * risk
path = astar.find_path(game.vault, game.thief.position, goal, extra_cost=extra)
```

The extra cost is never negative, so the Manhattan heuristic stays admissible.
Add `through_locked_doors=True` when the goal is a locked door.

### With Greedy

Greedy chooses tiles by `h` only, so edge costs do not change its choices. Pass
the risk inside the heuristic instead:

```python
from algorithms import greedy
from algorithms.grid_graph import GridGraph
from algorithms.search_core import manhattan, run_search

risks = model.risk_map(game)
graph = GridGraph(game.vault)
steps = greedy.search(graph, start, goal,
                      heuristic=lambda t, g: manhattan(t, g) + 10 * risks.get(t, 0))
result = run_search("Greedy", steps, graph)
```

The weight (10 here) is only an example and has not been tuned.

## Notes

* Ask for a new risk map after the game has moved on (the proposal: once per replan).
* Use `model.risk_map` or `extra_cost` for many tiles; calling `tile_risk` in a
  loop is slow.
* A `.joblib` file can run code when loaded: only load files you trust.
* The saved models need the pinned scikit-learn version. With another version,
  run `python -m ml.train_models` again.
* Limitations are listed at the end of the report.
