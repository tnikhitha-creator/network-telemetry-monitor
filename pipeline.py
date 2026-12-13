"""Detection pipeline shared by run.py (local mode) and consumer.py (Kafka mode).

For each probe: run both detectors on each metric, keep a recent history per
host, compute the host health score, and return any alerts.
"""
from collections import defaultdict, deque

from detector import EWMA, RollingZScore
from health import health_score, status

METRICS = ("latency_ms", "tcp_ms", "dns_ms")
HISTORY = 120  # points per host used for the health score


class Processor:
    def __init__(self):
        self.zscore = defaultdict(RollingZScore)
        self.ewma = defaultdict(EWMA)
        self.loss = defaultdict(lambda: deque(maxlen=HISTORY))
        self.latency = defaultdict(lambda: deque(maxlen=HISTORY))
        self.flags = defaultdict(lambda: deque(maxlen=HISTORY))

    def process(self, probe):
        host = probe["host"]
        alerts = []
        any_flag = False
        for m in METRICS:
            value = probe.get(m)
            z_hit, z = self.zscore[(host, m)].update(value)
            e_hit, _ = self.ewma[(host, m)].update(value)
            if z_hit or e_hit:
                any_flag = True
                alerts.append({"ts": probe["ts"], "host": host, "metric": m, "value": value,
                               "zscore": z_hit, "ewma": e_hit})
        self.loss[host].append(probe.get("loss_pct", 0.0))
        self.latency[host].append(probe.get("latency_ms"))
        self.flags[host].append(any_flag)
        score = health_score(list(self.loss[host]), list(self.latency[host]), list(self.flags[host]))
        for a in alerts:
            a["health"] = score
        return alerts, score, status(score)
