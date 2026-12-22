"""Individuals / moving-range (I-MR) control chart (requirement MET-08).

    X chart : CL = x_bar,  limits = x_bar +/- 2.66 * MR_bar
    MR chart: CL = MR_bar, UCL = 3.267 * MR_bar
(constants for n = 2: 3/d2 = 2.66 with d2 = 1.128, D4 = 3.267)
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class ImrLimits:
    center: float
    lcl: float
    ucl: float
    mr_bar: float
    mr_ucl: float


def imr_limits(baseline) -> ImrLimits:
    x = np.asarray(baseline, dtype=float)
    if x.size < 2:
        raise ValueError("need at least 2 baseline points")
    mr_bar = float(np.mean(np.abs(np.diff(x))))
    c = float(x.mean())
    return ImrLimits(c, c - 2.66 * mr_bar, c + 2.66 * mr_bar, mr_bar, 3.267 * mr_bar)


def out_of_control(values, lim: ImrLimits) -> np.ndarray:
    """Indices of points beyond the X-chart limits (Western Electric rule 1)."""
    x = np.asarray(values, dtype=float)
    return np.flatnonzero((x > lim.ucl) | (x < lim.lcl))
