"""Crossed Gage R&R by ANOVA (requirement MET-05), AIAG MSA 4th ed. method.

Model: y_ijk = mu + P_i + O_j + (PO)_ij + e_ijk  (p parts, o operators, r replicates)

Variance components from mean squares:
    s2_repeat      = MS_E
    s2_interaction = (MS_PO - MS_E) / r
    s2_operator    = (MS_O  - MS_PO) / (p r)
    s2_part        = (MS_P  - MS_PO) / (o r)
If the interaction is not significant (p > alpha_pool, 0.25 by default), it is pooled into
the error term. Negative estimates are set to 0.

    GRR = sqrt(s2_repeat + s2_operator + s2_interaction)
    %GRR(tolerance) = 100 * 6 * GRR / T      (<10 % ok, 10-30 % conditional, >30 % reject)
    ndc = floor(1.41 * sigma_part / GRR)     (>= 5 required)
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from scipy import stats


@dataclass(frozen=True)
class GrrResult:
    ms: dict
    p_interaction: float
    pooled: bool
    var_repeat: float
    var_operator: float
    var_interaction: float
    var_part: float
    tolerance: float | None

    @property
    def grr(self) -> float:
        return math.sqrt(self.var_repeat + self.var_operator + self.var_interaction)

    @property
    def total(self) -> float:
        return math.sqrt(self.grr**2 + self.var_part)

    @property
    def pct_study_var(self) -> float:
        return 100 * self.grr / self.total if self.total > 0 else float("nan")

    @property
    def pct_tolerance(self) -> float:
        if not self.tolerance:
            return float("nan")
        return 100 * 6 * self.grr / self.tolerance

    @property
    def pct_contribution(self) -> float:
        return 100 * self.grr**2 / self.total**2 if self.total > 0 else float("nan")

    @property
    def ndc(self) -> int:
        if self.grr == 0:
            return 10**9
        return math.floor(1.41 * math.sqrt(self.var_part) / self.grr)

    @property
    def verdict(self) -> str:
        pct = self.pct_tolerance if self.tolerance else self.pct_study_var
        if pct < 10:
            return "acceptable"
        if pct <= 30:
            return "conditional"
        return "unacceptable"


def grr_anova(data, tolerance: float | None = None, alpha_pool: float = 0.25) -> GrrResult:
    """``data``: array of shape (parts, operators, replicates)."""
    y = np.asarray(data, dtype=float)
    if y.ndim != 3 or min(y.shape) < 2:
        raise ValueError("data must have shape (parts>=2, operators>=2, replicates>=2)")
    if not np.all(np.isfinite(y)):
        raise ValueError("non-finite measurement (open contact?): study invalid")
    p, o, r = y.shape
    gm = y.mean()
    m_p = y.mean(axis=(1, 2))
    m_o = y.mean(axis=(0, 2))
    m_po = y.mean(axis=2)

    ss_p = o * r * np.sum((m_p - gm) ** 2)
    ss_o = p * r * np.sum((m_o - gm) ** 2)
    ss_po = r * np.sum((m_po - m_p[:, None] - m_o[None, :] + gm) ** 2)
    ss_e = np.sum((y - m_po[:, :, None]) ** 2)

    df_p, df_o, df_po, df_e = p - 1, o - 1, (p - 1) * (o - 1), p * o * (r - 1)
    ms_p, ms_o, ms_po, ms_e = ss_p / df_p, ss_o / df_o, ss_po / df_po, ss_e / df_e

    f_po = ms_po / ms_e if ms_e > 0 else np.inf
    p_int = float(stats.f.sf(f_po, df_po, df_e)) if np.isfinite(f_po) else 0.0

    if p_int > alpha_pool:
        ms_err = (ss_po + ss_e) / (df_po + df_e)
        v_rep, v_int = ms_err, 0.0
        v_op = max((ms_o - ms_err) / (p * r), 0.0)
        v_part = max((ms_p - ms_err) / (o * r), 0.0)
        pooled = True
    else:
        v_rep = ms_e
        v_int = max((ms_po - ms_e) / r, 0.0)
        v_op = max((ms_o - ms_po) / (p * r), 0.0)
        v_part = max((ms_p - ms_po) / (o * r), 0.0)
        pooled = False

    ms = {"part": ms_p, "operator": ms_o, "interaction": ms_po, "error": ms_e}
    return GrrResult(ms, p_int, pooled, v_rep, v_op, v_int, v_part, tolerance)
