# Network Telemetry Anomaly Monitor

Probes hosts for ping latency/loss, TCP connect time and DNS lookup time, and stores the results in SQLite. Detects anomalies with a rolling z-score and an EWMA detector, and shows everything on a Streamlit dashboard. (Kafka streaming is being added.)

## Run
```
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python3 run.py
```

## Dashboard
```
streamlit run dashboard.py
```
Opens at http://localhost:8501 while `run.py` keeps collecting.

## Test
```
python3 -m pytest
```
