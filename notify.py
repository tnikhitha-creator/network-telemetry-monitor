"""Print incident open/close events (one line per incident, not per probe)."""
import time

from storage import save_incident


def fmt_ts(ts):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


def handle_events(db, events):
    for kind, inc in events:
        peak = "probe failed" if inc["peak"] is None else f"peak {inc['peak']:.1f} ms"
        if kind == "open":
            print(f"  INCIDENT OPEN  {inc['host']} {inc['metric']} at {fmt_ts(inc['start'])} ({peak})", flush=True)
        else:
            mins = (inc["end"] - inc["start"]) / 60
            print(f"  INCIDENT CLOSED {inc['host']} {inc['metric']} after {mins:.1f} min, "
                  f"{inc['alerts']} flagged probes, {peak}"
                  f"{', had failures' if inc['failed'] else ''}", flush=True)
            save_incident(db, inc)
