import math

import numpy as np
import pytest

from eol_twin.core.adc import Adc, AdcParams
from eol_twin.core.chain import MeasurementChain, resolution_ohm_per_lsb
from eol_twin.core.contact import F_REF_N, CarbonContact, ContactParams, LotParams, sample_lot
from eol_twin.core.decision import Limits, judge_pressed, judge_released

IDEAL_ADC = Adc(AdcParams(offset_lsb=0, gain_error=0, inl_lsb=0, noise_lsb_rms=0))


# ---------- contact (DUT-01) ----------
def test_contact_at_reference_force_equals_r0_plus_rs():
    c = CarbonContact(ContactParams(r0_ohm=70, rs_ohm=2))
    assert c.resistance(F_REF_N) == pytest.approx(72.0)


def test_contact_open_below_make_force():
    c = CarbonContact(ContactParams(f_make_n=0.3))
    assert math.isinf(c.resistance(0.29))
    assert math.isinf(c.resistance(0.0))


def test_contact_resistance_decreases_with_force():
    c = CarbonContact()
    r = [c.resistance(f) for f in (0.5, 1.0, 2.0, 4.0)]
    assert np.all(np.diff(r) < 0)


def test_holm_exponent_half_doubling_force_divides_by_sqrt2():
    c = CarbonContact(ContactParams(r0_ohm=100, rs_ohm=0, n=0.5))
    assert c.resistance(2 * F_REF_N) == pytest.approx(100 / math.sqrt(2))


def test_invalid_params_rejected():
    with pytest.raises(ValueError):
        ContactParams(r0_ohm=-1)
    with pytest.raises(ValueError):
        ContactParams(n=0)


def test_lot_median_close_to_target():
    rng = np.random.default_rng(1)
    lot = sample_lot(LotParams(r0_median_ohm=70, r0_sigma_log=0.25), 20000, rng)
    assert np.median([p.r0_ohm for p in lot]) == pytest.approx(70, rel=0.02)


# ---------- chain (DUT-02, MET-01) ----------
@pytest.mark.parametrize("r", [10.0, 30.0, 72.0, 150.0, 500.0])
def test_ideal_chain_inverts_within_half_lsb(r):
    ch = MeasurementChain(adc=IDEAL_ADC)
    _, r_hat = ch.measure(r, rng=None, n_avg=1)
    assert abs(r_hat - r) <= resolution_ohm_per_lsb(r) / 2 + 1e-9


def test_open_contact_reads_infinite():
    ch = MeasurementChain(adc=IDEAL_ADC)
    assert math.isinf(ch.measure(math.inf, rng=None)[1])


def test_resolution_meets_met01():
    # MET-01: resolution <= 5 % of T = 150 ohm -> 7.5 ohm
    assert resolution_ohm_per_lsb(150.0) < 7.5
    assert resolution_ohm_per_lsb(150.0) == pytest.approx(0.3229, rel=1e-3)


def test_ratiometric_pullup_error_gives_proportional_bias():
    # actual R_PU 1 % high, firmware uses nominal -> reading scaled by R_nom / R_actual
    ch = MeasurementChain(adc=IDEAL_ADC, r_pu_actual_ohm=1010.0)
    x = ch.ratio(100.0)
    code = x * 4096
    assert ch.code_to_ohm(code) == pytest.approx(100.0 * 1000 / 1010, rel=1e-9)


def test_noise_is_reduced_by_averaging():
    rng = np.random.default_rng(0)
    ch = MeasurementChain()
    single = [ch.measure(72.0, rng, n_avg=1)[1] for _ in range(2000)]
    avg = [ch.measure(72.0, rng, n_avg=16)[1] for _ in range(2000)]
    assert np.std(avg) < np.std(single) / 2.5


# ---------- decision (EOL-04) ----------
def test_guard_band_moves_acceptance_limit():
    lim = Limits(r_on_usl_ohm=150, guard_band_ohm=6)
    assert lim.r_on_al_ohm == 144
    assert judge_pressed(143.9, lim)[0]
    assert not judge_pressed(145.0, lim)[0]  # conforming to USL but not proven


def test_open_pressed_contact_fails():
    ok, cause = judge_pressed(math.inf, Limits())
    assert not ok and "open" in cause


def test_released_leak_fails_and_open_passes():
    assert judge_released(math.inf, Limits())[0]
    assert not judge_released(5_000.0, Limits())[0]


def test_guard_band_larger_than_tolerance_rejected():
    with pytest.raises(ValueError):
        Limits(r_on_usl_ohm=150, guard_band_ohm=150)
