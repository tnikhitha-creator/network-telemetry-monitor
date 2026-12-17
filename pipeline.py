"""Detection pipeline shared by run.py (local mode) and consumer.py (Kafka mode).

For each probe: run both detectors on each metric, keep a recent history per
host, compute the host health score, and return any alerts.
"""
from collections import defaultdict, deque

from detector import EWMA, RollingZScore
from health import health_score, status
from incidents import IncidentTracker

METRICS = ("latency_ms", "tcp_ms", "dns_ms")

# Minimum-size rule per metric: only alert if the value is at least this many ms
# AND this fraction away from the baseline. Real data showed that DNS and TCP
# are so steady that 2-3 ms wobbles had huge z-scores but meant nothing.
FLOORS = {
    "latency_ms": {"min_abs": 20.0, "min_rel": 0.5},
    "tcp_ms": {"min_abs": 30.0, "min_rel": 0.5},
    "dns_ms": {"min_abs": 20.0, "min_rel": 1.0},
}
HISTORY = 120  # points per host used for the health score


class Processor:
    def __init__(self):
        self.zscore = {}
        self.ewma = {}
        self.loss = defaultdict(lambda: deque(maxlen=HISTORY))
        self.latency = defaultdict(lambda: deque(maxlen=HISTORY))
        self.flags = defaultdict(lambda: deque(maxlen=HISTORY))
        self.incidents = IncidentTracker()
        self.events = []  # incident open/close events from the last process() call

    def process(self, probe):
        host = probe["host"]
        alerts = []
        self.events = []
        any_flag = False
        for m in METRICS:
            value = probe.get(m)
            key = (host, m)
            if key not in self.zscore:
                self.zscore[key] = RollingZScore(**FLOORS[m])
                self.ewma[key] = EWMA(**FLOORS[m])
            z_hit, z = self.zscore[key].update(value)
            e_hit, _ = self.ewma[key].update(value)
            if z_hit or e_hit:
                any_flag = True
                alerts.append({"ts": probe["ts"], "host": host, "metric": m, "value": value,
                               "zscore": z_hit, "ewma": e_hit})
            event = self.incidents.update(host, m, probe["ts"], value, z_hit or e_hit)
            if event:
                self.events.append(event)
        self.loss[host].append(probe.get("loss_pct", 0.0))
        self.latency[host].append(probe.get("latency_ms"))
        self.flags[host].append(any_flag)
        score = health_score(list(self.loss[host]), list(self.latency[host]), list(self.flags[host]))
        for a in alerts:
            a["health"] = score
        return alerts, score, status(score)
