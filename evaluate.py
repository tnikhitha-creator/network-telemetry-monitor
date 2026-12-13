"""Evaluate detectors on fault-injected data: precision, recall, F1.

Runs every detector over the same simulated series (same seeds) and scores
each point against the injected fault labels.

Usage:  python3 evaluate.py            (20 series x 2000 points)
        python3 evaluate.py --runs 50
"""
import argparse
import csv
import os

from detector import EWMA, RollingZScore
from simulate import generate

DETECTORS = {
    "z-score (before fix)": lambda: RollingZScore(window=60, threshold=3.0, freeze_on_anomaly=False),
    "z-score (fixed)": lambda: RollingZScore(window=60, threshold=3.0, max_frozen=120),
    "EWMA (before fix)": lambda: EWMA(alpha=0.1, threshold=3.0, freeze_on_anomaly=False),
    "EWMA (fixed)": lambda: EWMA(alpha=0.1, threshold=3.0, max_frozen=30),
}


def score(flags, labels):
    tp = sum(f and l for f, l in zip(flags, labels))
    fp = sum(f and not l for f, l in zip(flags, labels))
    fn = sum((not f) and l for f, l in zip(flags, labels))
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return tp, fp, fn, precision, recall, f1


def evaluate(detectors, runs=20, n=2000):
    return evaluate_seeds(detectors, range(runs), n)


def evaluate_seeds(detectors, seeds, n=2000):
    totals = {name: [0, 0, 0] for name in detectors}
    for seed in seeds:
        values, labels, _ = generate(n=n, seed=seed)
        for name, make in detectors.items():
            d = make()
            flags = [d.update(v)[0] for v in values]
            tp, fp, fn, *_ = score(flags, labels)
            t = totals[name]
            t[0] += tp; t[1] += fp; t[2] += fn
    results = []
    for name, (tp, fp, fn) in totals.items():
        p = tp / (tp + fp) if tp + fp else 0.0
        r = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * p * r / (p + r) if p + r else 0.0
        results.append({"detector": name, "precision": round(p, 3), "recall": round(r, 3),
                        "f1": round(f1, 3), "tp": tp, "fp": fp, "fn": fn})
    return results


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=20)
    ap.add_argument("--n", type=int, default=2000)
    ap.add_argument("--out", default="results/evaluation.csv")
    a = ap.parse_args()

    results = evaluate(DETECTORS, runs=a.runs, n=a.n)
    print(f"\n{a.runs} simulated series x {a.n} points each\n")
    print(f"{'Detector':<24}{'Precision':>10}{'Recall':>10}{'F1':>8}")
    for r in results:
        print(f"{r['detector']:<24}{r['precision']:>10.3f}{r['recall']:>10.3f}{r['f1']:>8.3f}")

    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with open(a.out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(results[0]))
        w.writeheader()
        w.writerows(results)
    print(f"\nsaved {a.out}")
