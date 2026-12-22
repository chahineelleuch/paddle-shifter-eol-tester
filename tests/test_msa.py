import numpy as np
import pandas as pd
import pytest
import statsmodels.api as sm
from statsmodels.formula.api import ols

from eol_twin.core.msa.attribute import attribute_agreement
from eol_twin.core.msa.grr_anova import grr_anova
from eol_twin.core.msa.linearity import linearity_study
from eol_twin.core.msa.spc import imr_limits, out_of_control
from eol_twin.core.msa.type1 import type1_study


def _simulate(p=10, o=3, r=3, sd_part=10.0, sd_op=1.0, sd_int=0.0, sd_rep=1.0, seed=0):
    rng = np.random.default_rng(seed)
    part = rng.normal(0, sd_part, p)[:, None, None]
    op = rng.normal(0, sd_op, o)[None, :, None]
    inter = rng.normal(0, sd_int, (p, o))[:, :, None] if sd_int else 0.0
    return 100 + part + op + inter + rng.normal(0, sd_rep, (p, o, r))


# ---------- Gage R&R (MET-05, LOG-03) ----------
def test_grr_mean_squares_match_statsmodels():
    y = _simulate(sd_int=0.8, seed=3)
    p, o, r = y.shape
    df = pd.DataFrame(
        [(i, j, y[i, j, k]) for i in range(p) for j in range(o) for k in range(r)],
        columns=["part", "op", "y"],
    )
    table = sm.stats.anova_lm(ols("y ~ C(part) * C(op)", data=df).fit(), typ=2)
    ms_ref = table["sum_sq"] / table["df"]
    res = grr_anova(y)
    assert res.ms["part"] == pytest.approx(ms_ref["C(part)"])
    assert res.ms["operator"] == pytest.approx(ms_ref["C(op)"])
    assert res.ms["interaction"] == pytest.approx(ms_ref["C(part):C(op)"])
    assert res.ms["error"] == pytest.approx(ms_ref["Residual"])


def test_grr_recovers_known_components_on_large_study():
    y = _simulate(p=60, o=20, r=10, sd_part=10, sd_op=1.0, sd_rep=1.0, seed=7)
    res = grr_anova(y)
    assert res.var_repeat == pytest.approx(1.0, rel=0.1)
    assert res.var_operator == pytest.approx(1.0, rel=0.6)  # few operators -> wide CI
    assert np.sqrt(res.var_part) == pytest.approx(10, rel=0.25)


def test_grr_percent_tolerance_and_ndc_formulas():
    y = _simulate(sd_part=10, sd_op=0.0, sd_rep=1.0, seed=1)
    res = grr_anova(y, tolerance=60.0)
    assert res.pct_tolerance == pytest.approx(100 * 6 * res.grr / 60.0)
    assert res.ndc == int(np.floor(1.41 * np.sqrt(res.var_part) / res.grr))
    assert res.verdict in {"acceptable", "conditional", "unacceptable"}


def test_grr_bad_gauge_is_unacceptable():
    y = _simulate(sd_part=1.0, sd_op=3.0, sd_rep=3.0, seed=2)
    assert grr_anova(y, tolerance=20.0).verdict == "unacceptable"


def test_grr_rejects_bad_shape():
    with pytest.raises(ValueError):
        grr_anova(np.zeros((10, 3)))


# ---------- Type 1 (MET-03) ----------
def test_type1_formulas():
    rng = np.random.default_rng(0)
    x = 100.2 + rng.normal(0, 0.5, 50)
    res = type1_study(x, x_ref=100.0, tolerance=30.0)
    s = np.std(x, ddof=1)
    assert res.cg == pytest.approx(0.2 * 30 / (6 * s))
    assert res.cgk == pytest.approx((0.1 * 30 - abs(np.mean(x) - 100)) / (3 * s))
    assert res.capable


def test_type1_detects_bias():
    rng = np.random.default_rng(0)
    res = type1_study(105 + rng.normal(0, 0.5, 50), x_ref=100.0, tolerance=30.0)
    assert res.bias_p_value < 0.001 and not res.capable


# ---------- linearity (MET-04) ----------
def test_linearity_flags_gain_error():
    rng = np.random.default_rng(0)
    ref = np.repeat([30, 60, 100, 130, 170], 10).astype(float)
    balanced = np.tile([0.3, -0.3], ref.size // 2)  # zero-mean noise at every reference
    good = linearity_study(ref, ref + balanced)
    bad = linearity_study(ref, ref * 1.02 + rng.normal(0, 0.3, ref.size))
    assert good.acceptable
    assert not bad.acceptable and bad.slope == pytest.approx(0.02, abs=0.003)


# ---------- attribute (MET-09) ----------
def test_attribute_rates():
    truth = np.array([True] * 8 + [False] * 2)
    dec = np.array([True] * 7 + [False] + [True, False])
    res = attribute_agreement(truth, dec)
    assert res.effectiveness == pytest.approx(0.8)
    assert res.miss_rate == pytest.approx(0.5)
    assert res.false_alarm_rate == pytest.approx(1 / 8)


# ---------- SPC (MET-08) ----------
def test_imr_limits_and_detection():
    base = np.array([10, 11, 10, 12, 11, 10, 11], dtype=float)
    lim = imr_limits(base)
    mr = np.mean(np.abs(np.diff(base)))
    assert lim.ucl == pytest.approx(base.mean() + 2.66 * mr)
    assert list(out_of_control([10.5, 20.0], lim)) == [1]
