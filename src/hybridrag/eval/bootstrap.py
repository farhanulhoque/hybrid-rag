"""Bootstrap confidence intervals.

An eval set is a *sample* of the questions users could ask, so every metric is an
estimate with sampling error. With a few hundred queries, a difference of 2-3 points
between two variants is frequently noise. Reporting intervals is what separates
"hybrid scored higher on my eval set" from "hybrid is better".

Two procedures:

  bootstrap_ci             CI for one variant's mean metric: resample queries with
                           replacement, recompute the mean, take percentiles.

  paired_bootstrap_delta   CI for the *difference* between two variants on the SAME
                           queries. Resampling per-query differences (a paired test)
                           removes between-query variance - hard queries are hard for
                           both systems - so it is far more sensitive than comparing two
                           separate CIs. If the 95% CI of the delta excludes 0, the
                           improvement is statistically significant at the 5% level.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class CI:
    mean: float
    lo: float
    hi: float

    def as_dict(self) -> dict:
        return {"mean": self.mean, "lo": self.lo, "hi": self.hi}


@dataclass
class Delta:
    delta: float
    lo: float
    hi: float
    p_value: float  # two-sided bootstrap p-value for H0: no difference

    @property
    def significant(self) -> bool:
        return self.lo > 0 or self.hi < 0

    def as_dict(self) -> dict:
        return {"delta": self.delta, "lo": self.lo, "hi": self.hi, "p_value": self.p_value,
                "significant": self.significant}


def _resampled_means(values: np.ndarray, n_boot: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = len(values)
    means = np.empty(n_boot)
    step = max(1, 2_000_000 // max(n, 1))  # bound memory for large eval sets
    for i in range(0, n_boot, step):
        idx = rng.integers(0, n, size=(min(step, n_boot - i), n))
        means[i : i + idx.shape[0]] = values[idx].mean(axis=1)
    return means


def bootstrap_ci(values, n_boot: int = 2000, alpha: float = 0.05, seed: int = 0) -> CI:
    v = np.asarray(values, dtype=float)
    if len(v) == 0:
        return CI(float("nan"), float("nan"), float("nan"))
    means = _resampled_means(v, n_boot, seed)
    lo, hi = np.percentile(means, [100 * alpha / 2, 100 * (1 - alpha / 2)])
    return CI(float(v.mean()), float(lo), float(hi))


def paired_bootstrap_delta(candidate, baseline, n_boot: int = 2000, alpha: float = 0.05, seed: int = 0) -> Delta:
    a, b = np.asarray(candidate, dtype=float), np.asarray(baseline, dtype=float)
    if a.shape != b.shape:
        raise ValueError("paired bootstrap needs the same queries for both systems")
    diffs = a - b
    means = _resampled_means(diffs, n_boot, seed)
    lo, hi = np.percentile(means, [100 * alpha / 2, 100 * (1 - alpha / 2)])
    p = 2 * min(float((means <= 0).mean()), float((means >= 0).mean()))
    return Delta(float(diffs.mean()), float(lo), float(hi), min(1.0, p))
