"""Read probes from Kafka, run detection + health score, store in SQLite, print alerts.

Offsets are committed only AFTER the probe is written to SQLite, so if the
consumer crashes nothing is lost (at-least-once delivery).

Usage:  python3 consumer.py
"""
import json
import os

from pipeline import Processor
from producer import TOPIC
from storage import connect, save_with_alerts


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
        alerts, score, state = proc.process(probe)
        save_with_alerts(db, probe, alerts)
        consumer.commit()
        print(f"{probe['host']:<16} latency={probe.get('latency_ms')} health={score} ({state})", flush=True)
        for a in alerts:
            print(f"  ALERT {a['host']} {a['metric']}={a['value']} "
                  f"zscore={a['zscore']} ewma={a['ewma']}", flush=True)


if __name__ == "__main__":
    main()
