"""Read probes from Kafka, run detection + health score, store in SQLite, print alerts.

Offsets are committed only AFTER the probe is written to SQLite, so if the
consumer crashes nothing is lost (at-least-once delivery). Probes that are
redelivered after a restart are recognised by (host, ts) and skipped, so
duplicates never reach the database (effectively-once storage).

Usage:  python3 consumer.py
"""
import json
import os

from notify import handle_events
from pipeline import Processor
from producer import TOPIC
from storage import connect, exists, save_with_alerts


def main():
    from kafka import KafkaConsumer
    consumer = KafkaConsumer(
        TOPIC,
        bootstrap_servers=os.getenv("KAFKA_BOOTSTRAP", "localhost:9092"),
        group_id="detector",
        auto_offset_reset="earliest",
        enable_auto_commit=False,
        value_deserializer=lambda b: json.loads(b.decode("utf-8")),
    )
    db = connect()
    proc = Processor()
    print("consumer started, waiting for probes...", flush=True)
    for msg in consumer:
        probe = msg.value
        if exists(db, probe["host"], probe["ts"]):
            # redelivered after a restart (at-least-once): already stored, skip it
            consumer.commit()
            continue
        alerts, score, state = proc.process(probe)
        save_with_alerts(db, probe, alerts)
        consumer.commit()
        print(f"{probe['host']:<16} latency={probe.get('latency_ms')} health={score} ({state})", flush=True)
        handle_events(db, proc.events)


if __name__ == "__main__":
    main()
