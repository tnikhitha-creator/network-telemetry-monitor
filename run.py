"""Probe each host every INTERVAL seconds, store results, print alerts."""
import time
from collections import defaultdict

from collector import probe
from detector import EWMA, RollingZScore
from storage import connect, save

HOSTS = ["google.com", "cloudflare.com", "github.com"]
METRICS = ["latency_ms", "tcp_ms", "dns_ms"]
INTERVAL = 30

# one detector per (host, metric)
zscore = defaultdict(RollingZScore)
ewma = defaultdict(EWMA)

if __name__ == "__main__":
    db = connect()
    while True:
        for host in HOSTS:
            r = probe(host)
            save(db, r)
            print(r, flush=True)
            for m in METRICS:
                z_hit, z = zscore[(host, m)].update(r[m])
                e_hit, e = ewma[(host, m)].update(r[m])
                if z_hit or e_hit:
                    print(f"ALERT {host} {m}={r[m]} zscore={z_hit} ewma={e_hit}", flush=True)
        time.sleep(INTERVAL)
