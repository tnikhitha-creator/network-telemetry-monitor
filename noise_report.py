"""Replay the real data in telemetry.db through the detectors, with and
without the minimum-size rule, and compare how many alerts each produces.

Usage:  python3 noise_report.py
"""
import sqlite3
from collections import Counter, defaultdict

from detector import EWMA, RollingZScore
from pipeline import FLOORS, METRICS


def load(path="telemetry.db"):
    db = sqlite3.connect(path)
    rows = db.execute(
        "SELECT ts, host, latency_ms, tcp_ms, dns_ms FROM probes ORDER BY ts").fetchall()
    # drop duplicate probes (same host within 5 s), e.g. if two collectors ran at once
    kept, last = [], {}
    for r in rows:
        if r[1] in last and r[0] - last[r[1]] < 5:
            continue
        last[r[1]] = r[0]
        kept.append(r)
    return rows, kept


def replay(rows, use_floors):
    dets = {}
    counts = Counter()
    for ts, host, *vals in rows:
        for m, v in zip(METRICS, vals):
            key = (host, m)
            if key not in dets:
                kw = FLOORS[m] if use_floors else {}
                dets[key] = (RollingZScore(**kw), EWMA(**kw))
            z_hit = dets[key][0].update(v)[0]
            e_hit = dets[key][1].update(v)[0]
            if z_hit or e_hit:
                counts[m] += 1
    return counts


if __name__ == "__main__":
    raw, rows = load()
    hours = (rows[-1][0] - rows[0][0]) / 3600
    hosts = len({r[1] for r in rows})
    print(f"{len(rows)} probes ({len(raw) - len(rows)} duplicates dropped), "
          f"{hosts} hosts, {hours:.1f} hours\n")
    before, after = replay(rows, False), replay(rows, True)
    print(f"{'Metric':<12}{'No floor':>10}{'With floor':>12}")
    for m in METRICS:
        print(f"{m:<12}{before[m]:>10}{after[m]:>12}")
    b, a = sum(before.values()), sum(after.values())
    print(f"{'total':<12}{b:>10}{a:>12}")
    print(f"\nalerts per hour: {b / hours:.1f} -> {a / hours:.1f}")
