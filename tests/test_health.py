import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from health import health_score, status


def test_perfect_host_scores_100():
    assert health_score([0] * 10, [20.0] * 10, [False] * 10) == 100.0


def test_full_loss_is_critical():
    s = health_score([100] * 10, [None] * 10, [True] * 10)
    assert s == 10.0
    assert status(s) == "Critical"


def test_some_anomalies_lower_score():
    s = health_score([0] * 10, [20.0] * 10, [True] * 2 + [False] * 8)
    assert s == 80.0
    assert status(s) == "Degraded"


def test_empty_input_is_healthy():
    assert health_score([], [], []) == 100.0
