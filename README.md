# Network Telemetry Anomaly Monitor

Probes hosts for ping latency/loss, TCP connect time and DNS lookup time, and stores the results in SQLite. (Detection, dashboard and Kafka are being added.)

## Run
```
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python3 run.py
```

## Test
```
python3 -m pytest
```
