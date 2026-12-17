import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pipeline import Processor
from producer import TOPIC, publish
from storage import connect, save_with_alerts


def probe(ts, latency, host="h"):
    return {"ts": ts, "host": host, "latency_ms": latency, "loss_pct": 0.0,
            "tcp_ms": 10.0 + (ts % 3) * 0.1, "dns_ms": 2.0 + (ts % 2) * 0.1}


def test_processor_quiet_then_alerts_on_spike():
    p = Processor()
    for t in range(100):
        alerts, score, _ = p.process(probe(t, 20.0 + (t % 5) * 0.2))
    assert score > 85
    alerts, _, _ = p.process(probe(100, 400.0))
    assert any(a["metric"] == "latency_ms" for a in alerts)


def test_failed_probe_alerts():
    p = Processor()
    alerts, _, _ = p.process(probe(0, None))
    assert any(a["metric"] == "latency_ms" for a in alerts)


def test_save_with_alerts(tmp_path):
    db = connect(str(tmp_path / "t.db"))
    r = probe(1, 500.0)
    save_with_alerts(db, r, [{"ts": 1, "host": "h", "metric": "latency_ms", "value": 500.0,
                              "zscore": True, "ewma": False, "health": 60.0}])
    assert db.execute("SELECT count(*) FROM probes").fetchone()[0] == 1
    assert db.execute("SELECT metric, zscore FROM alerts").fetchall() == [("latency_ms", 1)]


class FakeProducer:
    def __init__(self):
        self.sent = []

    def send(self, topic, key=None, value=None):
        self.sent.append((topic, key, value))


def test_publish_keys_by_host():
    fp = FakeProducer()
    publish(fp, probe(1, 20.0, host="google.com"))
    assert fp.sent[0][0] == TOPIC == "telemetry"
    assert fp.sent[0][1] == "google.com"


def test_redelivered_probe_is_not_stored_twice(tmp_path):
    db = connect(str(tmp_path / "t.db"))
    r = probe(1, 20.0)
    assert save_with_alerts(db, r, []) is True
    assert save_with_alerts(db, r, []) is False   # Kafka redelivery after a restart
    assert db.execute("SELECT count(*) FROM probes").fetchone()[0] == 1
