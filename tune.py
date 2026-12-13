"""Parameter sweep for both detectors, with a held-out test set.

Tuning set:   seeds 0-19     (choose the best settings here)
Holdout set:  seeds 100-119  (report final numbers here, never tuned on)

Usage:  python3 tune.py
Writes: results/ewma_sweep.csv, results/zscore_sweep.csv, results/tuned.csv
"""
import csv
import itertools
import os

from detector import EWMA, RollingZScore
from evaluate import evaluate_seeds

TUNE_SEEDS = range(0, 20)
HOLDOUT_SEEDS = range(100, 120)

EWMA_GRID = {"alpha": [0.02, 0.05, 0.1, 0.2, 0.3],
             "threshold": [2.0, 2.5, 3.0, 3.5, 4.0, 5.0],
             "max_frozen": [30, 60, 120, 240]}
ZSCORE_GRID = {"window": [30, 60, 120, 240],
               "threshold": [2.0, 2.5, 3.0, 3.5, 4.0, 5.0],
               "max_frozen": [30, 60, 120, 240]}


def sweep(name, cls, grid):
    rows = []
    keys = list(grid)
    for combo in itertools.product(*grid.values()):
        params = dict(zip(keys, combo))
        res = evaluate_seeds({name: lambda p=params: cls(**p)}, TUNE_SEEDS)[0]
        rows.append({**params, **{k: res[k] for k in ("precision", "recall", "f1")}})
    rows.sort(key=lambda r: r["f1"], reverse=True)
    return rows


def save(path, rows):
    os.makedirs("results", exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    ewma_rows = sweep("EWMA", EWMA, EWMA_GRID)
    z_rows = sweep("z-score", RollingZScore, ZSCORE_GRID)
    save("results/ewma_sweep.csv", ewma_rows)
    save("results/zscore_sweep.csv", z_rows)

    best_e = {k: ewma_rows[0][k] for k in EWMA_GRID}
    best_z = {k: z_rows[0][k] for k in ZSCORE_GRID}
    print("Best EWMA on tuning set:   ", best_e, "F1", ewma_rows[0]["f1"])
    print("Best z-score on tuning set:", best_z, "F1", z_rows[0]["f1"])

    final = evaluate_seeds({
        "z-score (original)": lambda: RollingZScore(window=60, threshold=3.0, freeze_on_anomaly=False),
        "z-score (tuned)": lambda: RollingZScore(**best_z),
        "EWMA (original)": lambda: EWMA(alpha=0.1, threshold=3.0, freeze_on_anomaly=False),
        "EWMA (fixed, untuned)": lambda: EWMA(alpha=0.1, threshold=3.0, max_frozen=30),
        "EWMA (tuned)": lambda: EWMA(**best_e),
    }, HOLDOUT_SEEDS)
    save("results/tuned.csv", final)

    print("\nHoldout set (seeds 100-119, never used for tuning)\n")
    print(f"{'Detector':<24}{'Precision':>10}{'Recall':>10}{'F1':>8}")
    for r in final:
        print(f"{r['detector']:<24}{r['precision']:>10.3f}{r['recall']:>10.3f}{r['f1']:>8.3f}")
