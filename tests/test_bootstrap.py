import numpy as np

from hybridrag.eval.bootstrap import bootstrap_ci, paired_bootstrap_delta


def test_ci_contains_mean_and_is_deterministic():
    v = np.random.default_rng(0).random(200)
    a, b = bootstrap_ci(v, seed=1), bootstrap_ci(v, seed=1)
    assert a.lo < a.mean < a.hi
    assert (a.lo, a.hi) == (b.lo, b.hi)


def test_ci_narrows_with_more_queries():
    rng = np.random.default_rng(0)
    small, large = bootstrap_ci(rng.random(50)), bootstrap_ci(rng.random(5000))
    assert (large.hi - large.lo) < (small.hi - small.lo)


def test_paired_delta_detects_consistent_small_gain():
    """A small gain on every query is significant when paired, even though the two
    systems' individual CIs overlap heavily. This is why the harness pairs."""
    rng = np.random.default_rng(0)
    base = rng.random(300)
    cand = np.clip(base + 0.03, 0, 1)
    d = paired_bootstrap_delta(cand, base)
    assert d.significant and d.lo > 0 and d.p_value < 0.05
    assert bootstrap_ci(cand).lo < bootstrap_ci(base).hi  # unpaired CIs overlap


def test_paired_delta_no_difference_is_not_significant():
    rng = np.random.default_rng(1)
    base = rng.random(300)
    cand = base + rng.normal(0, 0.2, 300)
    d = paired_bootstrap_delta(cand, base)
    assert not d.significant
