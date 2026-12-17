"""Group raw anomaly flags into incidents, so one outage is one alert.

The detectors flag every anomalous probe. During a 10-minute outage that is
dozens of flags for the same problem (alert fatigue). IncidentTracker opens an
incident for a (host, metric) once `confirm` probes have been flagged (so a
single one-probe blip never notifies anyone) and closes it only after `quiet`
normal probes in a row. Callers notify on "open" and "close" only.
"""


class IncidentTracker:
    def __init__(self, quiet=5, confirm=2):
        self.quiet = quiet
        self.confirm = confirm
        self.open = {}
        self.blips = 0  # flagged runs that never reached `confirm` (not notified)

    def update(self, host, metric, ts, value, flagged):
        """Return ("open", incident), ("close", incident) or None."""
        key = (host, metric)
        inc = self.open.get(key)
        if flagged:
            if inc is None:
                inc = {"host": host, "metric": metric, "start": ts, "end": ts, "alerts": 0,
                       "peak": None, "failed": False, "quiet": 0, "confirmed": False}
                self.open[key] = inc
            self._add(inc, ts, value)
            inc["quiet"] = 0
            if not inc["confirmed"] and inc["alerts"] >= self.confirm:
                inc["confirmed"] = True
                return ("open", inc)
            return None
        if inc is not None:
            inc["quiet"] += 1
            if inc["quiet"] >= self.quiet:
                del self.open[key]
                if inc["confirmed"]:
                    return ("close", inc)
                self.blips += 1
        return None

    @staticmethod
    def _add(inc, ts, value):
        inc["alerts"] += 1
        inc["end"] = ts
        if value is None:
            inc["failed"] = True
        elif inc["peak"] is None or value > inc["peak"]:
            inc["peak"] = value
