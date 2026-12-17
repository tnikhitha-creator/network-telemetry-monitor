# Network Telemetry Anomaly Monitor

![CI](https://github.com/tnikhitha-creator/network-telemetry-monitor/actions/workflows/ci.yml/badge.svg)

Probes hosts for ping latency/loss, TCP connect time and DNS lookup time, and stores the results in SQLite. Detects anomalies with a rolling z-score and an EWMA detector, computes a 0-100 health score per host, streams probes through Kafka, and shows everything on a live Streamlit dashboard.

## Run
```
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python3 run.py
```

### Real-world alert noise
On real data, DNS and TCP connect times were so steady that 2-3 ms wobbles produced huge z-scores and flooded the alert log. A minimum-size rule (an alert also needs a real change of at least 20-30 ms and 50-100% of the baseline, see `FLOORS` in `pipeline.py`) fixes this. Replaying the first 24.2 hours of real data from 3 hosts (`python3 noise_report.py`):

| | Alerts | Alerts per hour |
|---|---|---|
| Without the minimum-size rule | 1042 | 43.0 |
| With the minimum-size rule | 216 | 8.9 |

The simulated evaluation above uses no floor, so its numbers are unchanged.

## Kafka mode
The collector publishes each probe as JSON to the Kafka topic `telemetry` (keyed by host, so each host's points stay in order). A separate consumer runs detection and the health score, writes probes and alerts to SQLite, and prints alerts. Offsets are committed only after the SQLite write, so a crash never loses data (at-least-once).
```
docker compose up -d kafka      # start Kafka (single node, KRaft mode)
python3 consumer.py             # terminal 1: detect + store
python3 run.py --kafka          # terminal 2: collect + publish
```
Without Kafka, `python3 run.py` does everything in one process.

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
| EWMA, fixed + tuned | alpha 0.02, threshold 2.5, re-baseline after 240 | 0.885 | 0.577 | 0.699 |

**What changed:** both detectors originally kept learning from anomalous points, so a long outage became the new "normal" and stopped being flagged. The fix keeps anomalous points out of the baseline and only re-baselines after a long run of anomalies (a real level shift).

**Takeaways:** the tuned z-score is the best overall (highest F1). Tuned EWMA has slightly higher precision but misses more of the subtle brownouts. EWMA also needs a warm-up that scales with alpha (about 2/alpha points); without it the variance starts too small and early points are falsely flagged.

**Limitations:** the data is synthetic (noise, daily drift, benign jitter, injected spikes/outages/brownouts). The best EWMA alpha and the re-baseline length sit at the edge of the search grid, so a wider sweep could move them. Real-world accuracy still needs checking against real incidents.

## Alert de-duplication (incidents)
The detectors flag every anomalous probe, so a 10-minute outage used to mean dozens of alert lines for one problem. `incidents.py` groups flags per host and metric into **incidents**. An incident opens once 2 probes in a row are flagged, so a one-probe blip notifies nobody. It closes after 5 normal probes. `run.py` and `consumer.py` now print one line when an incident opens and one when it closes, and closed incidents are stored in the `incidents` table. The raw per-probe flags still go to `alerts` for the dashboard.

## Data quality fixes
- **Laptop sleep.** A ping sent just before the machine sleeps gets its reply after it wakes, so the recorded "round trip" includes the sleep (up to 268 s in the real data). Each probe now compares wall-clock time with `time.monotonic()`, which stops during sleep, and drops probes that spanned a sleep. `ping` also has a hard 10 s deadline (`-t` on macOS, `-w` on Linux; on Linux `-t` would set the TTL).
- **Duplicate probes.** Kafka delivery is at-least-once, so a consumer restart can redeliver probes. The consumer now skips any probe already stored with the same `(host, ts)`, so storage is idempotent.

## Go port of the detectors
`go/detector` is a Go version of `detector.py` (rolling z-score with an O(1) ring buffer, EWMA, the baseline-freeze fix and the minimum-size rule), with tests that mirror `tests/test_detector.py`.
```
cd go && go test ./... && go test -bench . -benchmem ./detector
python3 bench.py      # the same per-point measurement for the Python detectors
```

## Results

### Real deployment
Snapshot of `telemetry.db` on 2026-12-17 (`python3 live_report.py`):

- **Hosts:** google.com, cloudflare.com, github.com, probed about every 30-40 s.
- **Coverage:** the probes span 111.8 hours (Dec 12 19:37 to Dec 17 11:19 CST). Only **40.4 hours per host** were actually collected, because the laptop slept for long stretches.
- **Probes:** 17,661 rows stored, but only 10,364 unique probes. A local `run.py` and the Kafka pipeline were running at the same time, so 7,291 rows came from a second collector, and 6 were exact Kafka redeliveries. Another 24 were sleep artifacts (latency above 10 s). Duplicates and sleep artifacts are both now prevented, as described above, and the numbers below exclude them.

Typical values, excluding sleep artifacts:

| Host | Latency p50 / p95 (ms) | TCP connect p50 / p95 (ms) | DNS p50 / p95 (ms) |
|---|---|---|---|
| google.com | 10.0 / 22.6 | 13.8 / 18.4 | 5.4 / 7.2 |
| cloudflare.com | 8.9 / 20.6 | 12.1 / 15.6 | 3.3 / 4.8 |
| github.com | 46.7 / 65.9 | 47.0 / 94.7 | 3.0 / 4.8 |

**Alert volume.** Replaying the real probes through the current pipeline (tuned detectors, minimum-size rule, incident grouping) produced 803 flagged probe-metrics, about 19.9 per collected hour. These were grouped into **155 incidents**, about 3.8 per hour and **5.2x fewer notifications**. Another 312 one-probe blips were never notified.

**A real incident: Dec 16, 00:38-00:47 CST.** All three hosts degraded at the same moment:
- Ping latency jumped from a normal 9-47 ms to 1.1-3.6 s.
- Packet loss reached 75%.
- TCP connects took up to 16.8 s or failed outright.
- DNS lookups stayed normal at 2-7 ms.
- A shorter blip at 00:31 hit cloudflare.com and github.com first.

Three unrelated destinations failing together points to a problem on the local side (Wi-Fi, home router or ISP), not at GitHub, Google or Cloudflare. No traceroute was captured at the time, so the exact hop is not confirmed. Capturing one automatically when an incident opens is the next step.

**Limitations.** This is one laptop on one home network, and about 36% coverage of the wall-clock span. There are no ground-truth labels for the real data, so precision and recall are measured only on the simulated faults (table above).

### Go vs Python, per-point detector cost
Measured on a MacBook Air (Apple M3, arm64) with `go test -bench . -benchmem ./detector` and `python3 bench.py` (CPython, best of 5 runs x 200,000 points):

| Detector | Python (ns/point) | Go (ns/point) | Speed-up |
|---|---|---|---|
| Rolling z-score | 480 | 11.1 | ~43x |
| EWMA | 397 | 6.45 (0 allocations) | ~62x |

## Test
```
python3 -m pytest          # Python tests
cd go && go test ./...     # Go tests
```
CI runs both on every push (`.github/workflows/ci.yml`).
