"""SQLite time-series storage for probe results."""
import sqlite3


def connect(path: str = "telemetry.db") -> sqlite3.Connection:
    db = sqlite3.connect(path)
    db.execute(
        """CREATE TABLE IF NOT EXISTS probes (
            ts REAL, host TEXT, latency_ms REAL, loss_pct REAL,
            tcp_ms REAL, dns_ms REAL)"""
    )
    db.execute("CREATE INDEX IF NOT EXISTS idx_host_ts ON probes(host, ts)")
    return db


def save(db: sqlite3.Connection, r: dict) -> None:
    db.execute(
        "INSERT INTO probes VALUES (?,?,?,?,?,?)",
        (r["ts"], r["host"], r["latency_ms"], r["loss_pct"], r["tcp_ms"], r["dns_ms"]),
    )
    db.commit()
