import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from detector import EWMA
from evaluate import score
from simulate import generate


def test_score_perfect():
    assert score([True, False, True], [1, 0, 1])[3:] == (1.0, 1.0, 1.0)


def test_score_counts():
    tp, fp, fn, p, r, f1 = score([True, True, False, False], [1, 0, 1, 0])
    assert (tp, fp, fn) == (1, 1, 1)
    assert p == 0.5 and r == 0.5


def test_generate_is_reproducible():
    assert generate(seed=3) == generate(seed=3)


def test_generate_has_faults():
    _, labels, kinds = generate(seed=1)
    assert sum(labels) > 0 and kinds


def test_unfixed_ewma_absorbs_outage():
    # without the fix, a long outage stops being flagged
    d = EWMA(freeze_on_anomaly=False)
    for _ in range(100):
        d.update(25.0 + (_ % 3))
    flags = [d.update(300.0)[0] for _ in range(40)]
    assert not all(flags)
