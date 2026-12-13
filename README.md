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

### Tuning
`tune.py` sweeps the detector settings on 20 simulated series (seeds 0-19) and reports final numbers on 20 **held-out** series (seeds 100-119) that were never used for tuning, so the scores are not overfit.
```
python3 tune.py
```

### Detector results (simulated faults, held-out set)
| Detector | Settings | Precision | Recall | F1 |
|---|---|---|---|---|
| z-score, original | window 60, threshold 3.0 | 0.664 | 0.068 | 0.123 |
| z-score, fixed + tuned | window 120, threshold 2.5, re-baseline after 240 | 0.852 | 0.765 | 0.806 |
| EWMA, original | alpha 0.1, threshold 3.0 | 0.428 | 0.031 | 0.058 |
| EWMA, fixed (untuned) | alpha 0.1, threshold 3.0, re-baseline after 30 | 0.716 | 0.433 | 0.539 |
| EWMA, fixed + tuned | alpha 0.02, threshold 2.5, re-baseline after 240 | 0.851 | 0.579 | 0.690 |

**What changed:** both detectors originally kept learning from anomalous points, so a long outage became the new "normal" and stopped being flagged. The fix keeps anomalous points out of the baseline and only re-baselines after a long run of anomalies (a real level shift).

**Takeaways:** the tuned z-score is the best overall. EWMA reaches the same precision but misses more of the subtle brownouts.

**Limitations:** the data is synthetic (noise, daily drift, benign jitter, injected spikes/outages/brownouts). The best EWMA alpha and the re-baseline length sit at the edge of the search grid, so a wider sweep could move them. Real-world accuracy still needs checking against real incidents.

## Test
```
python3 -m pytest
```
