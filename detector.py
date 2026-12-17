"""Streaming anomaly detectors: rolling z-score and EWMA.

Default parameters are the ones chosen by tune.py (see README).

Both take one value at a time and return (is_anomaly, score).
A value of None (probe failed, e.g. host unreachable) is always an anomaly.
"""
import math
from collections import deque


class RollingZScore:
    """Flag x if it is more than `threshold` standard deviations away from
    the mean of the last `window` normal points.

    freeze_on_anomaly=True applies the same fix as EWMA: anomalous points are
    kept OUT of the window, so a long outage cannot fill the window and start
    looking normal. After `max_frozen` anomalies in a row we accept it as a
    real level shift and restart the window from the new level.
    Running sums keep each update O(1) regardless of window size.
    """

    def __init__(self, window=120, threshold=2.5, min_points=20,
                 freeze_on_anomaly=True, max_frozen=240, min_abs=0.0, min_rel=0.0):
        self.window = window
        self.threshold = threshold
        self.min_points = min_points
        # minimum-size rule: a change must also be big in real units
        # (at least min_abs, and at least min_rel x the baseline) to count
        self.min_abs = min_abs
        self.min_rel = min_rel
        self.freeze_on_anomaly = freeze_on_anomaly
        self.max_frozen = max_frozen
        self.values = deque()
        self.total = 0.0
        self.total_sq = 0.0
        self.frozen = 0
        self.recent_anomalies = []

    def _add(self, x):
        self.values.append(x)
        self.total += x
        self.total_sq += x * x
        if len(self.values) > self.window:
            old = self.values.popleft()
            self.total -= old
            self.total_sq -= old * old

    def _reset(self, points):
        self.values.clear()
        self.total = self.total_sq = 0.0
        for p in points[-self.window:]:
            self._add(p)

    def update(self, x):
        if x is None:
            return True, math.inf
        n = len(self.values)
        if n < self.min_points:
            self._add(x)
            return False, 0.0
        mean = self.total / n
        var = max(self.total_sq / n - mean * mean, 0.0)
        std = max(math.sqrt(var), 1e-9)
        z = (x - mean) / std
        floor = max(self.min_abs, self.min_rel * abs(mean))
        anomaly = abs(z) > self.threshold and abs(x - mean) >= floor
        if not self.freeze_on_anomaly or not anomaly:
            self.frozen = 0
            self.recent_anomalies = []
            self._add(x)
        else:
            self.frozen += 1
            self.recent_anomalies.append(x)
            if self.frozen >= self.max_frozen:
                self._reset(self.recent_anomalies)
                self.frozen = 0
                self.recent_anomalies = []
        return anomaly, z


class EWMA:
    """Exponentially weighted mean/variance.

    The fix: when a point is anomalous we do NOT update the mean/variance,
    so an outage cannot drag the baseline toward itself and hide itself.
    If `max_frozen` anomalies happen in a row, we treat it as a real level
    shift (e.g. new network path) and re-baseline on the new level.
    """

    def __init__(self, alpha=0.02, threshold=2.5, warmup=20, max_frozen=240,
                 freeze_on_anomaly=True, min_abs=0.0, min_rel=0.0):
        self.alpha = alpha
        self.freeze_on_anomaly = freeze_on_anomaly
        self.threshold = threshold
        self.min_abs = min_abs
        self.min_rel = min_rel
        # a small alpha needs a longer warm-up, or the variance starts too small
        # and every early point looks anomalous
        self.warmup = max(warmup, round(2 / alpha))
        self.warm_values = []
        self.max_frozen = max_frozen
        self.mean = None
        self.var = 0.0
        self.n = 0
        self.frozen = 0

    def _learn(self, x):
        if self.mean is None:
            self.mean = x
            return
        diff = x - self.mean
        self.mean += self.alpha * diff
        self.var = (1 - self.alpha) * (self.var + self.alpha * diff * diff)

    def update(self, x):
        if x is None:
            return True, math.inf
        self.n += 1
        if self.n <= self.warmup:
            # warm-up: plain mean/variance of the first points, then switch to EWMA
            self.warm_values.append(x)
            if self.n == self.warmup:
                k = len(self.warm_values)
                self.mean = sum(self.warm_values) / k
                self.var = sum((v - self.mean) ** 2 for v in self.warm_values) / k
                self.warm_values = []
            return False, 0.0
        std = max(math.sqrt(self.var), 1e-9)
        z = (x - self.mean) / std
        floor = max(self.min_abs, self.min_rel * abs(self.mean))
        anomaly = abs(z) > self.threshold and abs(x - self.mean) >= floor
        if not self.freeze_on_anomaly:
            # original (buggy) behaviour: always learn, even from anomalies
            self._learn(x)
        elif anomaly:
            self.frozen += 1
            if self.frozen >= self.max_frozen:
                self.mean, self.var, self.frozen = x, self.var, 0
        else:
            self.frozen = 0
            self._learn(x)
        return anomaly, z
