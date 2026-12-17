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
    db.execute(
        """CREATE TABLE IF NOT EXISTS alerts (
            ts REAL, host TEXT, metric TEXT, value REAL,
            zscore INTEGER, ewma INTEGER, health REAL)"""
    )
    db.execute(
        """CREATE TABLE IF NOT EXISTS incidents (
            host TEXT, metric TEXT, start_ts REAL, end_ts REAL,
            alerts INTEGER, peak REAL, failed INTEGER)"""
    )
    return db


def save(db: sqlite3.Connection, r: dict) -> None:
    db.execute(
        "INSERT INTO probes VALUES (?,?,?,?,?,?)",
        (r["ts"], r["host"], r["latency_ms"], r["loss_pct"], r["tcp_ms"], r["dns_ms"]),
    )
    db.commit()


def exists(db: sqlite3.Connection, host: str, ts: float) -> bool:
    """True if this exact probe is already stored (uses idx_host_ts)."""
    return db.execute("SELECT 1 FROM probes WHERE host=? AND ts=? LIMIT 1",
                      (host, ts)).fetchone() is not None


def save_with_alerts(db: sqlite3.Connection, r: dict, alerts: list) -> bool:
    """Write a probe and its alerts in one transaction.

    Idempotent: Kafka delivery is at-least-once, so after a consumer restart the
    same probe can arrive twice. A probe already stored is skipped (returns False).
    """
    with db:
        if exists(db, r["host"], r["ts"]):
            return False
        db.execute(
            "INSERT INTO probes VALUES (?,?,?,?,?,?)",
            (r["ts"], r["host"], r["latency_ms"], r["loss_pct"], r["tcp_ms"], r["dns_ms"]),
        )
        for a in alerts:
            save_alert(db, a)
    return True


def save_alert(db: sqlite3.Connection, a: dict) -> None:
    db.execute(
        "INSERT INTO alerts VALUES (?,?,?,?,?,?,?)",
        (a["ts"], a["host"], a["metric"], a["value"], int(a["zscore"]), int(a["ewma"]), a["health"]),
    )


def save_incident(db: sqlite3.Connection, inc: dict) -> None:
    with db:
        db.execute(
            "INSERT INTO incidents VALUES (?,?,?,?,?,?,?)",
            (inc["host"], inc["metric"], inc["start"], inc["end"],
             inc["alerts"], inc["peak"], int(inc["failed"])),
        )
