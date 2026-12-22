"""Linearity and bias study (requirement MET-04).

For several references x_ref (>= 5 across the range) measured repeatedly, regress the bias
(measured - reference) on the reference value: bias = a + b * x_ref.
Linearity is acceptable when neither the slope b nor the intercept a is significant (p > 0.05).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import stats


@dataclass(frozen=True)
class LinearityResult:
    slope: float
    intercept: float
    slope_p: float
    intercept_p: float
    r_squared: float
    bias_per_ref: dict

    @property
    def acceptable(self) -> bool:
        return self.slope_p > 0.05 and self.intercept_p > 0.05


def linearity_study(references, measured) -> LinearityResult:
    ref = np.asarray(references, dtype=float)
    bias = np.asarray(measured, dtype=float) - ref
    if np.unique(ref).size < 2:
        raise ValueError("need at least two distinct reference values")
    res = stats.linregress(ref, bias)
    n = ref.size
    # p-value of the intercept (linregress only gives the slope's)
    t_a = res.intercept / res.intercept_stderr if res.intercept_stderr > 0 else np.inf
    p_a = float(2 * stats.t.sf(abs(t_a), n - 2))
    per_ref = {float(r): float(bias[ref == r].mean()) for r in np.unique(ref)}
    return LinearityResult(
        float(res.slope),
        float(res.intercept),
        float(res.pvalue),
        p_a,
        float(res.rvalue**2),
        per_ref,
    )
