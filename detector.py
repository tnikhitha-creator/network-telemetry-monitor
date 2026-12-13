"""Streaming anomaly detectors: rolling z-score and EWMA.

Both take one value at a time and return (is_anomaly, score).
A value of None (probe failed, e.g. host unreachable) is always an anomaly.
"""
import math
from collections import deque


class RollingZScore:
    """Flag x if it is more than `threshold` standard deviations away from
    the mean of the last `window` points."""

    def __init__(self, window=60, threshold=3.0, min_points=20):
        self.values = deque(maxlen=window)
        self.threshold = threshold
        self.min_points = min_points

    def update(self, x):
        if x is None:
            return True, math.inf
        if len(self.values) < self.min_points:
            self.values.append(x)
            return False, 0.0
        mean = sum(self.values) / len(self.values)
        var = sum((v - mean) ** 2 for v in self.values) / len(self.values)
        std = max(math.sqrt(var), 1e-9)
        z = (x - mean) / std
        self.values.append(x)
        return abs(z) > self.threshold, z


class EWMA:
    """Exponentially weighted mean/variance.

    The fix: when a point is anomalous we do NOT update the mean/variance,
    so an outage cannot drag the baseline toward itself and hide itself.
    If `max_frozen` anomalies happen in a row, we treat it as a real level
    shift (e.g. new network path) and re-baseline on the new level.
    """

    def __init__(self, alpha=0.1, threshold=3.0, warmup=20, max_frozen=30,
                 freeze_on_anomaly=True):
        self.alpha = alpha
        self.freeze_on_anomaly = freeze_on_anomaly
        self.threshold = threshold
        self.warmup = warmup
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
            self._learn(x)
            return False, 0.0
        std = max(math.sqrt(self.var), 1e-9)
        z = (x - self.mean) / std
        anomaly = abs(z) > self.threshold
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
