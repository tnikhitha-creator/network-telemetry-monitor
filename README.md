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

## Fault injection and evaluation
`simulate.py` generates synthetic latency series with labelled faults (short spikes, sustained outages, slow brownouts).
`evaluate.py` runs every detector on the same series and reports precision, recall and F1.
```
python3 simulate.py --seed 7 --out results/sim_seed7.csv   # look at one series
python3 evaluate.py                                        # score all detectors
```
Results are saved to `results/evaluation.csv`.

## Test
```
python3 -m pytest
```
