"""Fault injection: generate synthetic latency series with labelled faults.

Fault types
  spike     1-3 points at 4-10x the baseline (e.g. a single slow reply)
  outage    20-60 points of very high latency (+150-400 ms), a sustained incident
  brownout  30-80 points moderately raised (+5-8 standard deviations), a slow degradation

Each point gets a label: 1 if it is inside a fault, else 0.

Usage:  python3 simulate.py --seed 7 --out results/sim_seed7.csv
"""
import argparse
import csv
import os
import random


def generate(n=2000, seed=0, base=25.0, noise=2.0, n_faults=8, warmup=150):
    rng = random.Random(seed)
    values = [max(1.0, base + rng.gauss(0, noise)) for _ in range(n)]
    labels = [0] * n
    kinds = []

    pos = warmup
    for _ in range(n_faults):
        gap = rng.randint(80, 200)
        pos += gap
        kind = rng.choice(["spike", "outage", "brownout"])
        if kind == "spike":
            length = rng.randint(1, 3)
        elif kind == "outage":
            length = rng.randint(20, 60)
        else:
            length = rng.randint(30, 80)
        if pos + length >= n:
            break
        for i in range(pos, pos + length):
            if kind == "spike":
                values[i] = base * rng.uniform(4, 10)
            elif kind == "outage":
                values[i] = base + rng.uniform(150, 400)
            else:
                values[i] = base + noise * rng.uniform(5, 8)
            labels[i] = 1
        kinds.append((kind, pos, length))
        pos += length
    return values, labels, kinds


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--n", type=int, default=2000)
    ap.add_argument("--out", default="results/simulated.csv")
    a = ap.parse_args()
    values, labels, kinds = generate(n=a.n, seed=a.seed)
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with open(a.out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["i", "latency_ms", "is_fault"])
        w.writerows((i, round(v, 3), l) for i, (v, l) in enumerate(zip(values, labels)))
    print(f"wrote {a.out}: {a.n} points, faults: {kinds}")
