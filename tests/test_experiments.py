import math

import numpy as np
import pytest

from eol_twin import experiments as E
from eol_twin.core.contact import LotParams


def test_gum_and_monte_carlo_agree_within_15_percent():
    rng = np.random.default_rng(0)
    for r in (33.0, 150.0):
        gum = E.gum_budget(r)["U_ohm"]
        mc = E.monte_carlo_budget(r, rng, n=50_000)["U95_halfwidth_ohm"]
        assert mc == pytest.approx(gum, rel=0.15)


def test_gum_shares_sum_to_100():
    shares = [t["share_pct"] for t in E.gum_budget(100.0)["terms"]]
    assert sum(shares) == pytest.approx(100.0)


def test_manual_press_fails_grr_and_actuator_passes():
    res = E.grr_experiment(np.random.default_rng(1))
    assert res["manual"].verdict == "unacceptable"
    assert res["actuator"].verdict == "acceptable"


def test_guard_band_cuts_false_accepts_with_actuator():
    rng = np.random.default_rng(2)
    lot = LotParams(r0_median_ohm=100)
    u = E.guard_band_ohm(rng)["U_mp_ohm"]
    simple = E.decision_risk(rng, "actuator", 0.0, lot, n=60_000)
    guarded = E.decision_risk(rng, "actuator", u, lot, n=60_000)
    assert guarded["pfa"] < simple["pfa"]
    assert guarded["pfa"] <= 0.02  # ANSI/NCSL Z540.3 target (MET-07)


def test_manual_press_misses_most_bad_parts():
    d = E.decision_risk(
        np.random.default_rng(3), "manual", 0.0, LotParams(r0_median_ohm=100), n=60_000
    )
    assert d["miss_rate"] > 0.3


def test_spc_detects_actuator_drift_after_it_starts():
    s = E.spc_drift_experiment(np.random.default_rng(4))
    assert s["first_alarm_day"] is not None and s["first_alarm_day"] > 40


def test_vectorised_measurement_handles_open_contacts():
    # an open pill reads at (or near, with a negative ADC gain error) full scale:
    # infinite or very high, in any case far above R_off_min = 100 kohm
    m = E.measured_vectorised(np.array([100.0] + [math.inf] * 200), np.random.default_rng(5))
    assert math.isfinite(m[0])
    assert np.all(m[1:] > 1e5)


def test_same_seed_same_result():  # LOG-05
    a = E.decision_risk(np.random.default_rng(9), "manual", 0.0, LotParams(), n=5_000)
    b = E.decision_risk(np.random.default_rng(9), "manual", 0.0, LotParams(), n=5_000)
    assert a["pfa"] == b["pfa"] and a["pfr"] == b["pfr"]
