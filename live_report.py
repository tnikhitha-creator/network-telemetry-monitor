"""Summarise the real data in telemetry.db for the README.

Replays every stored probe through the current pipeline (detectors with the
minimum-size rule + incident grouping) and prints:
  - coverage: hosts, wall-clock span, hours actually collected
  - per-host p50 / p95 / p99 for each metric
  - data-quality issues: duplicate probes, sleep artifacts
  - flagged probes vs incidents, and incidents that hit several hosts at once

Usage:  python3 live_report.py [path/to/telemetry.db]
"""
import sqlite3
import sys
from collections import defaultdict

from incidents import IncidentTracker
from pipeline import METRICS, Processor

GAP_S = 300            # a gap longer than this between probes = collection stopped
SLEEP_ARTIFACT_MS = 10_000  # older runs (before sleep detection) recorded RTTs of minutes


def pct(vals, q):
    vals = sorted(vals)
    return vals[min(len(vals) - 1, int(len(vals) * q))]


def main(path):
    db = sqlite3.connect(path)
    rows = db.execute("SELECT ts, host, latency_ms, loss_pct, tcp_ms, dns_ms FROM probes "
                      "ORDER BY ts").fetchall()
    # Drop a probe if the same host was already probed < 5 s earlier: exact
    # Kafka redeliveries, or a second collector that was running in parallel.
    last, uniq, exact = {}, [], 0
    for r in rows:
        if r[1] in last and r[0] - last[r[1]] < 5:
            exact += r[0] == last[r[1]]
            continue
        last[r[1]] = r[0]
        uniq.append(r)
    artifacts = [r for r in uniq if r[2] is not None and r[2] > SLEEP_ARTIFACT_MS]
    clean = [r for r in uniq if not (r[2] is not None and r[2] > SLEEP_ARTIFACT_MS)]

    hosts = sorted({r[1] for r in uniq})
    span_h = (uniq[-1][0] - uniq[0][0]) / 3600
    covered = defaultdict(float)
    last = {}
    for ts, host, *_ in uniq:
        if host in last and ts - last[host] < GAP_S:
            covered[host] += ts - last[host]
        last[host] = ts

    print(f"hosts: {', '.join(hosts)}")
    print(f"span: {span_h:.1f} h   collected: "
          + ", ".join(f"{h} {covered[h] / 3600:.1f} h" for h in hosts))
    print(f"probes: {len(rows)} stored, {len(rows) - len(uniq)} duplicates "
          f"({exact} exact redeliveries, the rest from a second collector), "
          f"{len(artifacts)} sleep artifacts (latency > {SLEEP_ARTIFACT_MS // 1000} s)\n")

    print(f"{'host':<16}{'metric':<12}{'p50':>8}{'p95':>8}{'p99':>8}")
    for h in hosts:
        for i, m in enumerate(METRICS):
            vals = [r[2 + (0 if i == 0 else i + 1)] for r in clean if r[1] == h]
            vals = [v for v in vals if v is not None]
            print(f"{h:<16}{m:<12}{pct(vals, .5):>8.1f}{pct(vals, .95):>8.1f}{pct(vals, .99):>8.1f}")

    proc, flagged, incidents = Processor(), 0, []
    for ts, host, lat, loss, tcp, dns in clean:
        alerts, _, _ = proc.process({"ts": ts, "host": host, "latency_ms": lat,
                                     "loss_pct": loss, "tcp_ms": tcp, "dns_ms": dns})
        flagged += len(alerts)
        incidents += [inc for kind, inc in proc.events if kind == "close"]
    incidents += [i for i in proc.incidents.open.values() if i["confirmed"]]
    hours = sum(covered.values()) / len(hosts) / 3600
    print(f"\nreplay (current detectors + minimum-size rule):")
    print(f"  {flagged} flagged probe-metrics ({flagged / hours:.1f}/h) -> {len(incidents)} incidents "
          f"({len(incidents) / hours:.1f}/h); {proc.incidents.blips} one-probe blips not notified")

    # incidents that overlap in time on 2+ different hosts = likely a local problem
    incidents.sort(key=lambda i: i["start"])
    groups, cur = [], []
    for inc in incidents:
        if cur and inc["start"] <= max(i["end"] for i in cur) + 60:
            cur.append(inc)
        else:
            if cur:
                groups.append(cur)
            cur = [inc]
    if cur:
        groups.append(cur)
    multi = [g for g in groups if len({i["host"] for i in g}) >= 2]
    print(f"incident windows: {len(groups)}, of which {len(multi)} hit 2+ hosts at once\n")
    fmt = lambda t: __import__("time").strftime("%Y-%m-%d %H:%M", __import__("time").localtime(t))
    multi.sort(key=lambda g: -sum(i["alerts"] for i in g))
    for g in multi[:5]:
        start, end = min(i["start"] for i in g), max(i["end"] for i in g)
        peaks = {}
        for i in g:
            if i["peak"] is not None:
                peaks[(i["host"], i["metric"])] = max(peaks.get((i["host"], i["metric"]), 0), i["peak"])
        top = sorted(peaks.items(), key=lambda kv: -kv[1])[:4]
        print(f"{fmt(start)} -> {fmt(end)} ({(end - start) / 60:.1f} min), "
              f"hosts={sorted({i['host'] for i in g})}, flagged={sum(i['alerts'] for i in g)}, "
              f"failures={'yes' if any(i['failed'] for i in g) else 'no'}")
        print("   peaks: " + ", ".join(f"{h} {m} {v:.0f} ms" for (h, m), v in top))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "telemetry.db")
