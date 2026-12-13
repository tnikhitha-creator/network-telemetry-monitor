"""Publish probe results to the Kafka topic `telemetry` as JSON."""
import json
import os

TOPIC = "telemetry"


def make_producer(bootstrap=None):
    from kafka import KafkaProducer
    return KafkaProducer(
        bootstrap_servers=bootstrap or os.getenv("KAFKA_BOOTSTRAP", "localhost:9092"),
        key_serializer=lambda k: k.encode("utf-8"),
        value_serializer=lambda v: json.dumps(v).encode("utf-8"),
        acks="all",       # wait until Kafka has stored the message
        retries=5,
        linger_ms=10,
    )


def publish(producer, probe):
    """Key by host so all of one host's probes go to the same partition, in order."""
    producer.send(TOPIC, key=probe["host"], value=probe)
