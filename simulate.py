"""Fault injection: generate synthetic latency series with labelled faults.

Normal traffic is made realistic on purpose, so the test is not too easy:
  - Gaussian noise around the baseline
  - a slow daily-style drift of the baseline (sine wave, +/-3 ms)
  - benign jitter: ~2% of normal points get a random extra delay (NOT faults)

Fault types
  spike     1-3 points at 3-10x the baseline (e.g. a single slow reply)
  outage    20-150 points of very high latency (+100-400 ms), a sustained incident
  brownout  30-120 points only slightly raised (+2-5 standard deviations), hard to see

Each point gets a label: 1 if it is inside a fault, else 0.

Usage:  python3 simulate.py --seed 7 --out results/sim_seed7.csv
"""
import argparse
import csv
import math
import os
import random


def generate(n=2000, seed=0, base=25.0, noise=2.0, n_faults=8, warmup=150):
    rng = random.Random(seed)
    values = []
    for i in range(n):
        v = base + 3.0 * math.sin(2 * math.pi * i / 1000) + rng.gauss(0, noise)
        if rng.random() < 0.02:
            v += rng.expovariate(1 / (3 * noise))   # benign jitter, not a fault
        values.append(max(1.0, v))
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
            length = rng.randint(20, 150)
        else:
            length = rng.randint(30, 120)
        if pos + length >= n:
            break
        for i in range(pos, pos + length):
            if kind == "spike":
                values[i] = base * rng.uniform(3, 10)
            elif kind == "outage":
                values[i] = values[i] + rng.uniform(100, 400)
            else:
                values[i] = values[i] + noise * rng.uniform(2, 5)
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
