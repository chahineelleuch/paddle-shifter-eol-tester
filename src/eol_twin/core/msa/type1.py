"""Type 1 gauge study (requirement MET-03).

Repeated measurements (typically 50) of one reference of known value x_ref:

    Cg  = (K/100 * T) / (L * s)              K = 20 %, L = 6   (Bosch booklet 10 convention)
    Cgk = (K/200 * T - |bias|) / (L/2 * s)
    bias = mean - x_ref ;  significance by a one-sample t-test

Acceptance: Cg >= 1.33 and Cgk >= 1.33.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import stats


@dataclass(frozen=True)
class Type1Result:
    n: int
    mean: float
    s: float
    bias: float
    bias_p_value: float
    cg: float
    cgk: float

    @property
    def capable(self) -> bool:
        return self.cg >= 1.33 and self.cgk >= 1.33


def type1_study(values, x_ref: float, tolerance: float, k_pct: float = 20.0, l_sigma: float = 6.0):
    x = np.asarray(values, dtype=float)
    if x.size < 10:
        raise ValueError("Type 1 study needs at least 10 values (50 recommended)")
    if tolerance <= 0:
        raise ValueError("tolerance must be > 0")
    mean, s = float(x.mean()), float(x.std(ddof=1))
    bias = mean - x_ref
    if s == 0:
        p = 0.0 if bias != 0 else 1.0
        cg = cgk = float("inf")
    else:
        p = float(stats.ttest_1samp(x, x_ref).pvalue)
        cg = (k_pct / 100 * tolerance) / (l_sigma * s)
        cgk = (k_pct / 200 * tolerance - abs(bias)) / (l_sigma / 2 * s)
    return Type1Result(x.size, mean, s, bias, p, cg, cgk)
