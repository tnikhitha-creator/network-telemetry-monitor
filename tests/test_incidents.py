import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from incidents import IncidentTracker
from pipeline import Processor


def test_one_incident_for_a_burst_of_flags():
    t = IncidentTracker(quiet=3)
    events = [t.update("h", "latency_ms", ts, 500.0, True) for ts in range(10)]
    assert [e[0] for e in events if e] == ["open"]
    closes = [t.update("h", "latency_ms", ts, 20.0, False) for ts in range(10, 13)]
    kind, inc = closes[-1]
    assert kind == "close" and inc["alerts"] == 10 and inc["start"] == 0 and inc["end"] == 9


def test_short_gap_does_not_split_incident():
    t = IncidentTracker(quiet=3, confirm=1)
    t.update("h", "m", 0, 500.0, True)
    t.update("h", "m", 1, 20.0, False)
    t.update("h", "m", 2, 20.0, False)
    assert t.update("h", "m", 3, 600.0, True) is None   # still the same incident
    assert t.open[("h", "m")]["peak"] == 600.0


def test_single_blip_is_not_notified():
    t = IncidentTracker(quiet=2, confirm=2)
    assert t.update("h", "m", 0, 500.0, True) is None
    assert t.update("h", "m", 1, 20.0, False) is None
    assert t.update("h", "m", 2, 20.0, False) is None
    assert t.blips == 1


def test_failed_probe_marks_incident():
    t = IncidentTracker(quiet=1, confirm=1)
    t.update("h", "m", 0, None, True)
    kind, inc = t.update("h", "m", 1, 20.0, False)
    assert inc["failed"] and inc["peak"] is None


def test_processor_emits_open_event_once():
    p = Processor()
    for t in range(100):
        p.process({"ts": t, "host": "h", "latency_ms": 20.0 + (t % 5) * 0.2, "loss_pct": 0.0,
                   "tcp_ms": 10.0, "dns_ms": 2.0})
    opened = []
    for t in range(100, 110):
        p.process({"ts": t, "host": "h", "latency_ms": 900.0, "loss_pct": 0.0,
                   "tcp_ms": 10.0, "dns_ms": 2.0})
        opened += [e for e in p.events if e[0] == "open"]
    assert len(opened) == 1 and opened[0][1]["metric"] == "latency_ms"
