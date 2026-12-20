"""
evaluate_models.py - Test the saved models on vaults they have never seen.

    python -m ml.evaluate_models

Writes metrics.json, REPORT.md and plots into ml/reports/.

Besides the two models, a "constant guess" (always answer the average risk of
the training data) is measured, so we can see whether the models learned
anything at all.
"""

import argparse
import json
import os

import matplotlib
matplotlib.use("Agg")                  # draw into files, no window
import matplotlib.pyplot as plt
import numpy as np
from sklearn.metrics import (
    mean_absolute_error, mean_squared_error, r2_score, roc_auc_score, roc_curve,
)

from environment.game import Game, ACTION_WAIT
from environment.seeds import SPLIT_TRAIN, SPLIT_TEST, seeds_for_split
from ml.dataset import load_split
from ml.features import FEATURE_NAMES
from ml.predictor import load_model, read_model_info
from ml import settings

NAMES = {"random_forest": "Random Forest", "linear_regression": "Linear Regression",
         "constant_guess": "Constant guess"}


def score(y, predicted):
    mse = float(mean_squared_error(y, predicted))
    return {
        "mae": float(mean_absolute_error(y, predicted)),
        "mse_brier": mse,
        "rmse": mse ** 0.5,
        "r2": float(r2_score(y, predicted)),
        "roc_auc": float(roc_auc_score(y, predicted)),
    }


def auc_per_vault(y, predicted, seeds):
    """ROC-AUC separately for every test vault that has both labels."""
    values = []
    for seed in np.unique(seeds):
        mask = seeds == seed
        if 0 < y[mask].sum() < mask.sum():
            values.append(roc_auc_score(y[mask], predicted[mask]))
    return np.array(values)


def evaluate(data_dir=settings.DATA_DIR, model_dir=settings.MODEL_DIR,
             report_dir=settings.REPORT_DIR):
    os.makedirs(report_dir, exist_ok=True)
    info = read_model_info(model_dir)
    X_train, y_train, train_seeds = load_split(SPLIT_TRAIN, data_dir)
    X_test, y_test, test_seeds = load_split(SPLIT_TEST, data_dir)

    overlap = set(test_seeds) & (set(info["train_seeds"]) | set(info["validation_seeds"]))
    if overlap:
        raise ValueError("Leakage: test seeds were used before: " + str(sorted(overlap)[:5]))

    models = {name: load_model(name, model_dir)
              for name in ("random_forest", "linear_regression")}
    test_predictions = {name: model.predict(X_test) for name, model in models.items()}
    test_predictions["constant_guess"] = np.full(len(y_test), info["train_base_rate"])

    metrics = {"test": {}, "train": {}}
    for name, predicted in test_predictions.items():
        metrics["test"][name] = score(y_test, predicted)
    for name, model in models.items():
        metrics["train"][name] = score(y_train, model.predict(X_train))
        per_vault = auc_per_vault(y_test, test_predictions[name], test_seeds)
        metrics["test"][name]["auc_per_vault"] = {
            "vaults": len(per_vault), "median": float(np.median(per_vault)),
            "worst": float(per_vault.min()), "best": float(per_vault.max())}
    metrics["test_rows"] = len(y_test)
    metrics["test_vaults"] = len(np.unique(test_seeds))
    metrics["test_base_rate"] = float(y_test.mean())
    metrics["selected_model"] = info["selected_model"]
    metrics["best_on_test_by_brier"] = min(
        models, key=lambda name: metrics["test"][name]["mse_brier"])
    with open(os.path.join(data_dir, settings.MANIFEST_FILE)) as file:
        manifest = json.load(file)
    metrics["episodes"] = manifest["episodes"]
    metrics["episode_outcomes"] = manifest["episode_outcomes"]
    metrics["demo_vault_check"] = check_live_predictions(
        models[info["selected_model"]])

    with open(os.path.join(report_dir, "metrics.json"), "w") as file:
        json.dump(metrics, file, indent=1)
    plot_roc(y_test, test_predictions, report_dir)
    plot_calibration(y_test, test_predictions, report_dir)
    plot_metrics(metrics, report_dir)
    plot_importance(models["random_forest"], report_dir)
    plot_risk_map(models[info["selected_model"]], report_dir)
    write_report(metrics, info, report_dir)
    for name, values in metrics["test"].items():
        print(f"{NAMES[name]:<18} test  MAE {values['mae']:.4f}  Brier {values['mse_brier']:.4f}"
              f"  R2 {values['r2']:.4f}  AUC {values['roc_auc']:.4f}")
    print("Report saved in", report_dir)
    return metrics


def check_live_predictions(model):
    """Predict on real games (unseen test vaults and the demo vault)."""
    lowest, highest, tiles = 1.0, 0.0, 0
    for seed in [None] + seeds_for_split(SPLIT_TEST, 20, first_seed=100_000):
        game = Game(seed=seed)
        for _ in range(10):
            game.step(ACTION_WAIT)
        risks = np.array(list(model.risk_map(game).values()))
        if not np.isfinite(risks).all() or risks.min() < 0 or risks.max() > 1:
            raise ValueError(f"Bad prediction on vault {seed}")
        lowest, highest = min(lowest, risks.min()), max(highest, risks.max())
        tiles += len(risks)
    return {"vaults": 21, "tiles": tiles, "lowest": float(lowest), "highest": float(highest)}


# ---------------------------------------------------------------------------
# Plots
# ---------------------------------------------------------------------------
def _save(figure, report_dir, name):
    figure.tight_layout()
    figure.savefig(os.path.join(report_dir, name), dpi=120)
    plt.close(figure)


def plot_roc(y, predictions, report_dir):
    figure, axes = plt.subplots(figsize=(6, 5))
    for name in ("random_forest", "linear_regression"):
        false_rate, true_rate, _ = roc_curve(y, predictions[name])
        axes.plot(false_rate, true_rate,
                  label=f"{NAMES[name]} (AUC {roc_auc_score(y, predictions[name]):.3f})")
    axes.plot([0, 1], [0, 1], "--", color="grey", label="Random guessing")
    axes.set(xlabel="False positive rate", ylabel="True positive rate",
             title="ROC curve on unseen test vaults")
    axes.legend()
    _save(figure, report_dir, "roc_curve.png")


def plot_calibration(y, predictions, report_dir):
    """When the model says 30 %, does danger happen about 30 % of the time?"""
    figure, axes = plt.subplots(figsize=(6, 5))
    edges = np.linspace(0, 1, 11)
    for name in ("random_forest", "linear_regression"):
        predicted = predictions[name]
        groups = np.clip(np.digitize(predicted, edges) - 1, 0, 9)
        used = [g for g in range(10) if (groups == g).sum() >= 50]
        axes.plot([predicted[groups == g].mean() for g in used],
                  [y[groups == g].mean() for g in used], marker="o", label=NAMES[name])
    axes.plot([0, 1], [0, 1], "--", color="grey", label="Perfect")
    axes.set(xlabel="Predicted risk", ylabel="Observed share of danger",
             title="Calibration on unseen test vaults")
    axes.legend()
    _save(figure, report_dir, "calibration.png")


def plot_metrics(metrics, report_dir):
    figure, panels = plt.subplots(1, 4, figsize=(13, 3.8))
    names = ["random_forest", "linear_regression", "constant_guess"]
    choices = [("mae", "MAE (lower better)"), ("mse_brier", "Brier / MSE (lower better)"),
               ("r2", "R squared (higher better)"), ("roc_auc", "ROC-AUC (higher better)")]
    for axes, (key, title) in zip(panels, choices):
        axes.bar(["Forest", "Linear", "Constant"], [metrics["test"][n][key] for n in names],
                 color=["#0e7490", "#fb923c", "#94a3b8"])
        axes.set_title(title, fontsize=10)
    _save(figure, report_dir, "metric_comparison.png")


def plot_importance(model, report_dir):
    importance = model.estimator.feature_importances_
    order = np.argsort(importance)
    figure, axes = plt.subplots(figsize=(7, 6))
    axes.barh([FEATURE_NAMES[i] for i in order], importance[order], color="#0e7490")
    axes.set_title("Random Forest feature importance (from training)")
    _save(figure, report_dir, "feature_importance.png")


def plot_risk_map(model, report_dir):
    """The predicted risk on a test vault that is not even in the dataset."""
    seed = seeds_for_split(SPLIT_TEST, 1, first_seed=100_000)[0]
    game = Game(seed=seed)
    for _ in range(10):
        game.step(ACTION_WAIT)
    picture = np.full((game.vault.height, game.vault.width), np.nan)
    for (x, y), risk in model.risk_map(game).items():
        picture[y, x] = risk
    figure, axes = plt.subplots(figsize=(10, 5.5))
    axes.set_facecolor("#1f2937")
    image = axes.imshow(picture, cmap="inferno", vmin=0, vmax=1)
    for guard in game.security.guards:
        axes.plot(guard.x, guard.y, "o", color="cyan", markersize=9)
    for camera in game.security.cameras:
        axes.plot(camera.x, camera.y, "s", color="white", markersize=8)
    axes.set_title(f"Predicted risk, unseen vault seed {seed}, tick {game.tick} "
                   "(circles: guards, squares: cameras)")
    figure.colorbar(image, ax=axes, shrink=0.8, label="risk")
    _save(figure, report_dir, "risk_map_example.png")


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------
def write_report(metrics, info, report_dir):
    selected = NAMES[info["selected_model"]]
    lines = [
        "# Learned heuristic: evaluation report", "",
        "Generated by `python -m ml.evaluate_models`. All numbers below are measured.", "",
        f"* Target: the thief is seen or caught within {info['horizon']} ticks of entering a tile.",
        f"* Training rows: {info['train_rows']} from {len(info['train_seeds'])} vaults.",
        f"* Test rows: {metrics['test_rows']} from {metrics['test_vaults']} vaults "
        "never used for training or model selection.",
        f"* Share of dangerous moves in the test data: {metrics['test_base_rate']:.3f}", "",
        f"* Games simulated: {metrics['episodes']}, ending as "
        + ", ".join(f"{name} {count}" for name, count in
                    sorted(metrics["episode_outcomes"].items())) + ".", "",
        "## Test results (unseen vaults)", "",
        "| Model | MAE | MSE (Brier) | RMSE | R² | ROC-AUC |",
        "|---|---|---|---|---|---|",
    ]
    for name, v in metrics["test"].items():
        lines.append(f"| {NAMES[name]} | {v['mae']:.4f} | {v['mse_brier']:.4f} | "
                     f"{v['rmse']:.4f} | {v['r2']:.4f} | {v['roc_auc']:.4f} |")
    lines += [
        "", "MSE of a 0/1 target equals the Brier score, so they share a column.", "",
        "## Choice of model", "",
        f"**{selected}** was selected because it had the lowest error on the validation "
        "vaults (" + ", ".join(f"{NAMES[n]} {e:.5f}" for n, e in
                               info["validation_mse"].items()) + ").",
        f"On the test vaults the lowest Brier score belongs to "
        f"**{NAMES[metrics['best_on_test_by_brier']]}**.", "",
        "## Is it memorising?", "",
        "The features contain no coordinates and no seed. Training vs unseen test:", "",
        "| Model | Brier train | Brier test | AUC train | AUC test |",
        "|---|---|---|---|---|",
    ]
    for name, v in metrics["train"].items():
        t = metrics["test"][name]
        lines.append(f"| {NAMES[name]} | {v['mse_brier']:.4f} | {t['mse_brier']:.4f} | "
                     f"{v['roc_auc']:.4f} | {t['roc_auc']:.4f} |")
    lines += ["", "ROC-AUC measured vault by vault (test vaults):", ""]
    for name in metrics["train"]:
        a = metrics["test"][name]["auc_per_vault"]
        lines.append(f"* {NAMES[name]}: median {a['median']:.3f}, worst {a['worst']:.3f}, "
                     f"best {a['best']:.3f} over {a['vaults']} vaults")
    check = metrics["demo_vault_check"]
    lines += [
        "", f"Live check: {check['tiles']} predictions on {check['vaults']} vaults outside the "
        f"dataset were all finite and between {check['lowest']:.3f} and {check['highest']:.3f}.",
        "", "## Plots", "",
        "![metrics](metric_comparison.png)", "![roc](roc_curve.png)",
        "![calibration](calibration.png)", "![importance](feature_importance.png)",
        "![risk map](risk_map_example.png)", "",
        "## Limitations", "",
        "* The data comes from a scripted simulation thief. Risks reflect how that thief "
        "behaves after entering a tile; a very different thief may see different risks.",
        "* Most simulated games end with the thief caught, so dangerous situations are "
        "very common in the data. Treat the output as a relative risk for comparing tiles, "
        "not as the chance a skilled thief would be caught.",
        "* Moves near the thief are what gets sampled; far-away tiles in a risk map are an "
        "extrapolation.",
        "* The security is the built-in scripted one. Retrain after the Security AI or the "
        "game rules change.",
        "* Prediction quality is not the same as better pathfinding: whether risk-aware A* "
        "escapes more often has not been measured here.", "",
    ]
    with open(os.path.join(report_dir, "REPORT.md"), "w", encoding="utf-8") as file:
        file.write("\n".join(lines))


def main():
    parser = argparse.ArgumentParser(description="Evaluate the tile-risk models.")
    parser.add_argument("--data", default=settings.DATA_DIR)
    parser.add_argument("--models", default=settings.MODEL_DIR)
    parser.add_argument("--reports", default=settings.REPORT_DIR)
    options = parser.parse_args()
    evaluate(options.data, options.models, options.reports)


if __name__ == "__main__":
    main()
