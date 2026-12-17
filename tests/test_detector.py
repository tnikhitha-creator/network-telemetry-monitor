import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from detector import EWMA, RollingZScore


def normal_series(n=100, seed=1):
    rng = random.Random(seed)
    return [20 + rng.gauss(0, 1) for _ in range(n)]


def test_zscore_quiet_on_normal_data():
    d = RollingZScore()
    flags = [d.update(x)[0] for x in normal_series()]
    assert sum(flags) <= 2


def test_zscore_flags_spike():
    d = RollingZScore()
    for x in normal_series():
        d.update(x)
    assert d.update(80)[0]


def test_ewma_flags_spike():
    d = EWMA()
    for x in normal_series():
        d.update(x)
    assert d.update(80)[0]


def test_ewma_keeps_flagging_during_outage():
    # The bug we fixed: a long outage used to be absorbed into the baseline.
    d = EWMA(max_frozen=1000)
    for x in normal_series():
        d.update(x)
    flags = [d.update(80)[0] for _ in range(20)]
    assert all(flags)


def test_ewma_rebaselines_after_level_shift():
    d = EWMA(max_frozen=10)
    for x in normal_series():
        d.update(x)
    for _ in range(10):
        d.update(80)
    assert not d.update(80)[0]


def test_failed_probe_is_anomaly():
    assert RollingZScore().update(None)[0]
    assert EWMA().update(None)[0]


def test_min_abs_floor_ignores_tiny_changes():
    # very steady metric (like DNS): a 3 ms wobble has a huge z-score but is meaningless
    steady = [2.0 + (i % 3) * 0.01 for i in range(100)]
    plain, floored = RollingZScore(), RollingZScore(min_abs=20.0)
    for x in steady:
        plain.update(x)
        floored.update(x)
    assert plain.update(5.0)[0]
    assert not floored.update(5.0)[0]
    assert floored.update(200.0)[0]
