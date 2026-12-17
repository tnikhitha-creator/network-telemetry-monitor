import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from collector import parse_ping
from storage import connect, save

MAC_OK = """4 packets transmitted, 4 packets received, 0.0% packet loss
round-trip min/avg/max/stddev = 10.1/12.5/15.0/1.2 ms"""
MAC_DOWN = "4 packets transmitted, 0 packets received, 100.0% packet loss"


def test_parse_ping_ok():
    assert parse_ping(MAC_OK) == {"loss_pct": 0.0, "latency_ms": 12.5}


def test_parse_ping_down():
    assert parse_ping(MAC_DOWN) == {"loss_pct": 100.0, "latency_ms": None}


def test_save_and_read(tmp_path):
    db = connect(str(tmp_path / "t.db"))
    save(db, {"ts": 1.0, "host": "h", "latency_ms": 5.0, "loss_pct": 0.0,
              "tcp_ms": 7.0, "dns_ms": 2.0})
    assert db.execute("SELECT host, latency_ms FROM probes").fetchall() == [("h", 5.0)]


from collector import ping_command, slept


def test_ping_has_deadline_on_mac_and_linux():
    assert ping_command("h", platform="darwin")[3] == "-t"   # macOS: -t is a timeout
    assert ping_command("h", platform="linux")[3] == "-w"    # Linux: -t would be TTL


def test_sleep_detection():
    assert not slept(wall_elapsed=4.0, mono_elapsed=3.9)
    assert slept(wall_elapsed=240.0, mono_elapsed=4.0)       # laptop slept mid-probe
