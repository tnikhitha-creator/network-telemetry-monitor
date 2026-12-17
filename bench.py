"""Per-point cost of the Python detectors, to compare with the Go port.

Uses the same kind of series as go/detector (10,000 normal points around 20 ms,
cycled) so the numbers are comparable to `go test -bench .`.

Usage:  python3 bench.py
"""
import random
import timeit

from detector import EWMA, RollingZScore

N = 200_000


def series():
    rng = random.Random(42)
    return [20 + rng.gauss(0, 1) for _ in range(10_000)]


def per_point_ns(make):
    s = series()
    d = make()

    def run():
        for i in range(N):
            d.update(s[i % len(s)])

    best = min(timeit.repeat(run, number=1, repeat=5))
    return best / N * 1e9


if __name__ == "__main__":
    for name, make in [("RollingZScore", RollingZScore), ("EWMA", EWMA)]:
        print(f"{name:<14} {per_point_ns(make):8.0f} ns/point (best of 5 runs x {N:,} points)")
