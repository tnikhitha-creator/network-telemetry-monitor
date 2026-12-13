"""Collect probes every INTERVAL seconds.

  python3 run.py           local mode: collect, detect, store, print alerts
  python3 run.py --kafka   Kafka mode: collect and publish only
                           (consumer.py does detection and storage)
"""
import argparse
import time

from collector import probe

HOSTS = ["google.com", "cloudflare.com", "github.com"]
INTERVAL = 30


def run_local():
    from pipeline import Processor
    from storage import connect, save_with_alerts
    db, proc = connect(), Processor()
    while True:
        for host in HOSTS:
            r = probe(host)
            alerts, score, state = proc.process(r)
            save_with_alerts(db, r, alerts)
            print(f"{host:<16} latency={r['latency_ms']} loss={r['loss_pct']}% health={score} ({state})", flush=True)
            for a in alerts:
                print(f"  ALERT {a['host']} {a['metric']}={a['value']} "
                      f"zscore={a['zscore']} ewma={a['ewma']}", flush=True)
        time.sleep(INTERVAL)


def run_kafka():
    from producer import make_producer, publish
    producer = make_producer()
    print("publishing to Kafka topic 'telemetry'...", flush=True)
    while True:
        for host in HOSTS:
            r = probe(host)
            publish(producer, r)
            print(f"sent {host} latency={r['latency_ms']}", flush=True)
        producer.flush()
        time.sleep(INTERVAL)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--kafka", action="store_true", help="publish to Kafka instead of processing locally")
    args = ap.parse_args()
    run_kafka() if args.kafka else run_local()
