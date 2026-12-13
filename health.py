"""Health score (0-100) for a host from its recent probes and anomalies."""
import math


def health_score(loss_pcts, latencies, anomaly_flags):
    """
    loss_pcts:     recent packet-loss values (0-100)
    latencies:     recent latency values in ms (None = probe failed)
    anomaly_flags: recent True/False anomaly results

    Penalties:
      packet loss   up to 50 points  (2 points per 1% average loss)
      anomalies     up to 40 points  (share of recent points flagged)
      jitter        up to 10 points  (how far p95 latency sits above the median)
    """
    score = 100.0

    if loss_pcts:
        avg_loss = sum(loss_pcts) / len(loss_pcts)
        score -= min(50.0, avg_loss * 2)

    if anomaly_flags:
        share = sum(bool(f) for f in anomaly_flags) / len(anomaly_flags)
        score -= min(40.0, share * 100)

    vals = sorted(v for v in latencies if v is not None and not math.isnan(v))
    if len(vals) >= 5:
        median = vals[len(vals) // 2]
        p95 = vals[min(len(vals) - 1, int(len(vals) * 0.95))]
        if median > 0:
            score -= min(10.0, max(0.0, (p95 / median - 1) * 10))

    return round(max(0.0, score), 1)


def status(score):
    if score >= 85:
        return "Healthy"
    if score >= 60:
        return "Degraded"
    return "Critical"
