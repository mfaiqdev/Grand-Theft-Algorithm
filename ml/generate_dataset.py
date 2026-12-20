"""
generate_dataset.py - Play real games and record what happened.

    python -m ml.generate_dataset                       (600 vaults x 10 games)
    python -m ml.generate_dataset --vaults 40 --episodes 2      a quick run

ONE ROW = one move of the thief into a tile.
    features   describe that tile BEFORE the move (see features.py)
    label      1 if the thief is seen by a camera or guard, or caught, during
               the next HORIZON ticks (the move itself is tick 1); else 0

If a game ends (escape, no energy, step limit) before the HORIZON ticks are
over and nothing happened, the true label is unknown, so the row is dropped.

Seeds are split into train / validation / test by environment/seeds.py.  The
same settings always produce the same dataset.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
import multiprocessing
import os
import random
import time

from environment.game import (
    Game, ACTION_VECTORS, MAX_EPISODE_STEPS, STATUS_CAUGHT,
)
from environment.seeds import split_of_seed, SPLITS
from ml.features import FeatureExtractor, FEATURE_NAMES
from ml.simulation_thief import SimulationThief
from ml import settings

COLUMNS = ["seed", "split", "episode", "tick"] + FEATURE_NAMES + ["label"]


def run_episode(seed, episode):
    """
    Play one game.  Returns (rows, outcome).  Each row is a list in COLUMNS
    order.
    """
    rng = random.Random(f"{seed}-{episode}")
    game = Game(seed=seed)
    thief = SimulationThief(rng)
    extractor = FeatureExtractor(game)

    moves = []             # (tick, features) of every move into a new tile
    danger_ticks = set()   # ticks on which the thief was seen or caught

    while not game.is_over() and game.tick < MAX_EPISODE_STEPS:
        action = thief.choose_action(game)
        before = game.thief.position
        dx, dy = ACTION_VECTORS[action]
        target = (before[0] + dx, before[1] + dy)

        # Describe the tile BEFORE the game moves on, so nothing from the
        # future can leak into the features.
        features = None
        if target != before and game.vault.is_walkable(*target):
            extractor.refresh()
            features = extractor.features_for(target)

        game.step(action)
        if features is not None and game.thief.position == target:
            moves.append((game.tick, features))
        if game.seen_now or game.status == STATUS_CAUGHT:
            danger_ticks.add(game.tick)
    game.mark_timeout()

    rows = []
    for tick, features in moves:
        window = range(tick, tick + settings.HORIZON)
        if any(t in danger_ticks for t in window):
            label = 1
        elif window[-1] <= game.tick:
            label = 0
        else:
            continue                       # the game ended too early to know
        rows.append([seed, split_of_seed(seed), episode, tick] + features + [label])
    return rows, game.status


def run_vault(job):
    """All episodes of one vault (this is what each worker process does)."""
    seed, episodes = job
    rows, outcomes = [], {}
    for episode in range(episodes):
        episode_rows, outcome = run_episode(seed, episode)
        rows.extend(episode_rows)
        outcomes[outcome] = outcomes.get(outcome, 0) + 1
    layout = "".join("".join(row) for row in Game(seed=seed).vault.grid)
    return seed, rows, outcomes, hashlib.sha256(layout.encode()).hexdigest()


def generate(vaults, episodes, out_dir, processes=None, first_seed=0):
    """Write the dataset and the seed manifest.  Returns the manifest."""
    os.makedirs(out_dir, exist_ok=True)
    started = time.time()
    jobs = [(seed, episodes) for seed in range(first_seed, first_seed + vaults)]
    processes = processes or os.cpu_count() or 1

    if processes == 1:
        results = [run_vault(job) for job in jobs]
    else:
        with multiprocessing.Pool(processes) as pool:
            results = pool.map(run_vault, jobs, chunksize=4)   # keeps seed order

    seeds = {split: [] for split in SPLITS}
    rows_per_split = {split: 0 for split in SPLITS}
    positives = {split: 0 for split in SPLITS}
    outcomes = {}
    layout_hashes = {}
    data_hash = hashlib.sha256()
    data_path = os.path.join(out_dir, settings.DATASET_FILE)

    # mtime=0 and no file name inside the gzip: the same data gives the same file
    with open(data_path, "wb") as raw, \
            gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as packed, \
            io.TextIOWrapper(packed, encoding="utf-8", newline="") as text:
        writer = csv.writer(text, lineterminator="\n")
        writer.writerow(COLUMNS)
        for seed, rows, vault_outcomes, layout_hash in results:
            split = split_of_seed(seed)
            seeds[split].append(seed)
            layout_hashes[str(seed)] = layout_hash
            rows_per_split[split] += len(rows)
            positives[split] += sum(row[-1] for row in rows)
            for name, count in vault_outcomes.items():
                outcomes[name] = outcomes.get(name, 0) + count
            for row in rows:
                writer.writerow(row)
                data_hash.update((",".join(map(str, row)) + "\n").encode())

    manifest = {
        "settings": {"vaults": vaults, "first_seed": first_seed,
                     "episodes_per_vault": episodes, "horizon": settings.HORIZON,
                     "max_episode_steps": MAX_EPISODE_STEPS},
        "split_rule": "seed % 20: 0-13 train, 14-16 validation, 17-19 test",
        "features": FEATURE_NAMES,
        "episodes": vaults * episodes,
        "episode_outcomes": outcomes,
        "rows": rows_per_split,
        "positive_rate": {s: positives[s] / rows_per_split[s] if rows_per_split[s] else 0.0
                          for s in SPLITS},
        "distinct_layouts": len(set(layout_hashes.values())),
        "seeds": seeds,
        "layout_sha256": layout_hashes,
        "rows_sha256": data_hash.hexdigest(),
    }
    with open(os.path.join(out_dir, settings.MANIFEST_FILE), "w") as file:
        json.dump(manifest, file, indent=1)
    print(f"{manifest['episodes']} games, {sum(rows_per_split.values())} rows, "
          f"{time.time() - started:.1f} s with {processes} process(es)")
    print("Outcomes:", outcomes)
    print("Share of dangerous moves:",
          {s: round(r, 4) for s, r in manifest["positive_rate"].items()})
    print("Saved", data_path)
    return manifest


def main():
    parser = argparse.ArgumentParser(description="Create the tile-risk dataset.")
    parser.add_argument("--vaults", type=int, default=settings.DEFAULT_VAULTS)
    parser.add_argument("--episodes", type=int, default=settings.DEFAULT_EPISODES_PER_VAULT)
    parser.add_argument("--first-seed", type=int, default=0)
    parser.add_argument("--processes", type=int, help="default: one per CPU core")
    parser.add_argument("--out", default=settings.DATA_DIR)
    options = parser.parse_args()
    generate(options.vaults, options.episodes, options.out, options.processes,
             options.first_seed)


if __name__ == "__main__":
    main()
