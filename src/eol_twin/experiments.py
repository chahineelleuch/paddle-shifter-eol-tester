"""Metrology experiments on the simulated station (requirements MET-02..MET-09).

Each function returns plain data (dicts / arrays) so it can be unit-tested and plotted
separately (``studies/run_all.py``). All randomness comes from an explicit Generator (LOG-05).

The measuring circuit is inside the part. Each module measures its own
pill with its own pull-up resistor and ADC, so module-to-module errors (R_PU tolerance, ADC
gain/offset/INL) are invisible to a Gage R&R on a few parts (they are confounded with part
variation). They must be covered by the uncertainty budget and the guard band.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

import numpy as np

from .actuation import ForceActuator, ManualOperator
from .core.chain import MeasurementChain
from .core.contact import F_REF_N, ContactParams, LotParams, sample_lot
from .core.decision import Limits
from .core.msa.attribute import attribute_agreement
from .core.msa.grr_anova import grr_anova
from .core.msa.linearity import linearity_study
from .core.msa.spc import imr_limits, out_of_control
from .core.msa.type1 import type1_study
from .dut.module import Key, ModuleConfig, PaddleModule

FS = 4096  # 12-bit full scale used by the firmware conversion


# ---------------------------------------------------------------------------
# Uncertainty inputs shared by GUM, Monte Carlo and the risk simulation
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class UncertaintyInputs:
    """Half-widths (uniform) or standard deviations (normal). Illustrative values (H-03)."""

    r_pu_nom_ohm: float = 1000.0
    r_pu_tol: float = 0.01  # uniform +/-, 1 % resistor
    tcr_ppm: float = 100.0
    dtemp_c: float = 10.0  # uniform +/- around 25 °C
    gain: float = 0.002  # uniform +/-
    offset_lsb: float = 2.0  # uniform +/-
    inl_lsb: float = 2.0  # uniform +/- (bow amplitude)
    noise_lsb_rms: float = 0.7  # normal, per conversion
    n_avg: int = 16


def _code(r, e_rpu, dtemp, g, off, inl, noise, quant, ui: UncertaintyInputs):
    r_pu = ui.r_pu_nom_ohm * (1 + e_rpu) * (1 + ui.tcr_ppm * 1e-6 * dtemp)
    x = r / (r + r_pu)
    return FS * x * (1 + g) + off + inl * np.sin(np.pi * x) + noise + quant


def _r_hat(code, ui: UncertaintyInputs):
    return ui.r_pu_nom_ohm * code / (FS - code)


GUM_TERMS = (
    # name, standard uncertainty function, kind
    ("R_PU tolerance", lambda ui: ui.r_pu_tol / math.sqrt(3)),
    ("R_PU temperature", lambda ui: ui.dtemp_c / math.sqrt(3)),
    ("ADC gain", lambda ui: ui.gain / math.sqrt(3)),
    ("ADC offset", lambda ui: ui.offset_lsb / math.sqrt(3)),
    ("ADC INL", lambda ui: ui.inl_lsb / math.sqrt(3)),
    ("ADC noise (avg)", lambda ui: ui.noise_lsb_rms / math.sqrt(ui.n_avg)),
    ("Quantisation (avg)", lambda ui: (1 / math.sqrt(12)) / math.sqrt(ui.n_avg)),
)


def gum_budget(r_ohm: float, ui: UncertaintyInputs = UncertaintyInputs()) -> dict:
    """Law of propagation of uncertainty (JCGM 100) with numerical sensitivity coefficients."""
    x0 = np.zeros(7)

    def f(v):
        return _r_hat(_code(r_ohm, *v, ui=ui), ui)

    rows, var = [], 0.0
    for i, (name, ufun) in enumerate(GUM_TERMS):
        u = ufun(ui)
        h = max(u, 1e-9) * 1e-3
        xp, xm = x0.copy(), x0.copy()
        xp[i] += h
        xm[i] -= h
        c = (f(xp) - f(xm)) / (2 * h)
        contrib = (c * u) ** 2
        var += contrib
        rows.append({"term": name, "u_input": u, "c": c, "u_ohm": abs(c * u)})
    uc = math.sqrt(var)
    for row in rows:
        row["share_pct"] = 100 * row["u_ohm"] ** 2 / var
    return {"r_ohm": r_ohm, "bias_ohm": f(x0) - r_ohm, "uc_ohm": uc, "U_ohm": 2 * uc, "terms": rows}


def monte_carlo_budget(
    r_ohm: float,
    rng: np.random.Generator,
    n: int = 200_000,
    ui: UncertaintyInputs = UncertaintyInputs(),
) -> dict:
    """Propagation of distributions (JCGM 101)."""
    k = ui.n_avg
    v = [
        rng.uniform(-ui.r_pu_tol, ui.r_pu_tol, n),
        rng.uniform(-ui.dtemp_c, ui.dtemp_c, n),
        rng.uniform(-ui.gain, ui.gain, n),
        rng.uniform(-ui.offset_lsb, ui.offset_lsb, n),
        rng.uniform(-ui.inl_lsb, ui.inl_lsb, n),
        rng.normal(0, ui.noise_lsb_rms / math.sqrt(k), n),
        rng.uniform(-0.5, 0.5, n) / math.sqrt(k),
    ]
    err = _r_hat(_code(r_ohm, *v, ui=ui), ui) - r_ohm
    lo, hi = np.percentile(err, [2.5, 97.5])
    return {
        "r_ohm": r_ohm,
        "mean_err_ohm": float(err.mean()),
        "std_ohm": float(err.std(ddof=1)),
        "U95_halfwidth_ohm": float((hi - lo) / 2),
        "interval_ohm": (float(lo), float(hi)),
    }


# ---------------------------------------------------------------------------
# Helpers on the module model (same code path as the station, without CAN timing)
# ---------------------------------------------------------------------------
def make_part(contact: ContactParams, rng: np.random.Generator, serial: str = "SN") -> PaddleModule:
    chain = MeasurementChain.draw(rng)
    return PaddleModule(
        config=ModuleConfig(serial=serial, bounce_ms=0.0),
        chain=chain,
        contacts={k: contact for k in Key},
        rng=rng,
    )


def measure_pressed(part: PaddleModule, force_n: float, key: Key = Key.UP) -> float:
    part.set_force(key, force_n)
    part.step(20.0)
    r = part.diag_resistance(key)[1]
    part.set_force(key, 0.0)
    part.step(20.0)
    return r


def measure_reference(part: PaddleModule, r_ref: float, rng: np.random.Generator) -> float:
    """Measure a precision reference resistor wired in place of the pill (Type 1 / linearity)."""
    _, r = part.chain.measure(r_ref, rng, n_avg=part.config.n_avg_diag)
    return r


# ---------------------------------------------------------------------------
# MET-03 / MET-04
# ---------------------------------------------------------------------------
def type1_experiment(rng, refs=(33.0, 100.0, 150.0), n=50, tolerance=150.0):
    part = make_part(ContactParams(), rng)
    out = {}
    for r_ref in refs:
        vals = [measure_reference(part, r_ref, rng) for _ in range(n)]
        out[r_ref] = type1_study(vals, r_ref, tolerance)
    return out


def linearity_experiment(rng, refs=(30.0, 60.0, 100.0, 130.0, 170.0), reps=10):
    part = make_part(ContactParams(), rng)
    ref = np.repeat(refs, reps).astype(float)
    meas = np.array([measure_reference(part, r, rng) for r in ref])
    return linearity_study(ref, meas), ref, meas


# ---------------------------------------------------------------------------
# MET-05 / MET-06
# ---------------------------------------------------------------------------
DEFAULT_OPERATORS = (
    ManualOperator("op_light", mean_force_n=1.0),
    ManualOperator("op_medium", mean_force_n=2.0),
    ManualOperator("op_strong", mean_force_n=3.5),
)


def grr_data(rng, appraisers, n_parts=10, reps=3, lot: LotParams | None = None):
    lot = lot or LotParams()
    contacts = sample_lot(lot, n_parts, rng)
    parts = [make_part(c, rng, f"P{i:02d}") for i, c in enumerate(contacts)]
    y = np.empty((n_parts, len(appraisers), reps))
    for r in range(reps):
        for j, who in enumerate(appraisers):
            for i in rng.permutation(n_parts):  # randomised run order
                y[i, j, r] = measure_pressed(parts[i], who.press_force(rng))
    return y


def grr_experiment(rng, tolerance=150.0, n_parts=10, reps=3, lot: LotParams | None = None):
    manual = grr_anova(grr_data(rng, DEFAULT_OPERATORS, n_parts, reps, lot), tolerance)
    actuators = [ForceActuator(f"act{i}") for i in range(3)]  # 3 stations/fixtures
    act = grr_anova(grr_data(rng, actuators, n_parts, reps, lot), tolerance)
    return {"manual": manual, "actuator": act}


def force_sd_sweep(rng, sds=(0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.3), seeds=5, tolerance=150.0):
    """%GRR(tolerance) versus actuator force spread -> required actuator capability (MET-06)."""
    out = []
    for sd in sds:
        vals = []
        for _ in range(seeds):
            acts = [ForceActuator(f"a{i}", sd_n=sd) for i in range(3)]
            sub = np.random.default_rng(rng.integers(1 << 32))
            try:
                vals.append(grr_anova(grr_data(sub, acts), tolerance).pct_tolerance)
            except ValueError:  # an open-contact reading: the study itself fails
                vals.append(math.inf)
        out.append((sd, float(np.median(vals)), float(np.max(vals))))
    return out


# ---------------------------------------------------------------------------
# MET-07 / MET-09: decision risks (vectorised)
# ---------------------------------------------------------------------------
def measured_vectorised(r_true_at_force, rng, ui: UncertaintyInputs = UncertaintyInputs()):
    """Each part = its own module (own R_PU, own ADC errors), n_avg averaged conversions."""
    n, k = r_true_at_force.size, ui.n_avg
    e_rpu = rng.uniform(-ui.r_pu_tol, ui.r_pu_tol, n)
    dtemp = rng.uniform(-ui.dtemp_c, ui.dtemp_c, n)
    g = rng.uniform(-ui.gain, ui.gain, n)
    off = rng.uniform(-ui.offset_lsb, ui.offset_lsb, n)
    inl = rng.uniform(-ui.inl_lsb, ui.inl_lsb, n)
    r_pu = ui.r_pu_nom_ohm * (1 + e_rpu) * (1 + ui.tcr_ppm * 1e-6 * dtemp)
    finite = np.isfinite(r_true_at_force)
    r_safe = np.where(finite, r_true_at_force, 0.0)
    x = np.where(finite, r_safe / (r_safe + r_pu), 1.0)
    analog = FS * x * (1 + g) + off + inl * np.sin(np.pi * x)
    codes = np.rint(analog[:, None] + rng.normal(0, ui.noise_lsb_rms, (n, k)))
    codes = np.clip(codes, 0, FS - 1).mean(axis=1)
    with np.errstate(divide="ignore"):
        return np.where(codes >= FS - 1, np.inf, _r_hat(codes, ui))


def lot_forces(mode: str, n: int, rng) -> np.ndarray:
    if mode == "actuator":
        a = ForceActuator()
        return np.maximum(rng.normal(a.set_force_n, a.sd_n, n), 0.0)
    ops = DEFAULT_OPERATORS
    idx = rng.integers(0, len(ops), n)
    out = np.empty(n)
    for j, op in enumerate(ops):
        m = idx == j
        sigma = math.sqrt(math.log(1 + op.cv**2))
        mu = math.log(op.mean_force_n) - sigma**2 / 2
        out[m] = rng.lognormal(mu, sigma, m.sum())
    return out


def decision_risk(
    rng, mode: str, guard_band_ohm: float, lot: LotParams, n: int = 200_000, usl: float = 150.0
):
    r0 = lot.r0_median_ohm * np.exp(rng.normal(0, lot.r0_sigma_log, n))
    nexp = np.clip(rng.normal(lot.n_mean, lot.n_sd, n), 0.2, 1.2)
    r_spec = r0 + lot.rs_ohm  # value at the specification force F_REF (the truth)
    f = lot_forces(mode, n, rng)
    with np.errstate(divide="ignore"):
        r_at_f = np.where(f >= lot.f_make_n, r0 * (f / F_REF_N) ** (-nexp) + lot.rs_ohm, np.inf)
    meas = measured_vectorised(r_at_f, rng)
    lim = Limits(r_on_usl_ohm=usl, guard_band_ohm=guard_band_ohm)
    good = r_spec <= usl
    accept = meas <= lim.r_on_al_ohm
    att = attribute_agreement(good, accept)
    return {
        "mode": mode,
        "guard_band_ohm": guard_band_ohm,
        "bad_fraction": float((~good).mean()),
        "pfa": float((accept & ~good).mean()),  # unconditional, as in ANSI/NCSL Z540.3
        "pfr": float((~accept & good).mean()),
        "miss_rate": att.miss_rate,
        "false_alarm_rate": att.false_alarm_rate,
        "effectiveness": att.effectiveness,
        "r_spec": r_spec[:3000],
        "meas": meas[:3000],
    }


def guard_band_ohm(
    rng,
    ui: UncertaintyInputs = UncertaintyInputs(),
    usl: float = 150.0,
    actuator: ForceActuator | None = None,
    lot: LotParams | None = None,
) -> dict:
    """U of the measurement PROCESS at the limit (actuator mode): module chain + force spread."""
    actuator = actuator or ForceActuator()
    lot = lot or LotParams()
    ms = gum_budget(usl, ui)
    # force contribution: dR/dF = -n (R - Rs) / F at F_REF
    sens = lot.n_mean * (usl - lot.rs_ohm) / actuator.set_force_n
    u_force = sens * actuator.sd_n
    uc = math.sqrt(ms["uc_ohm"] ** 2 + u_force**2)
    return {"uc_ms_ohm": ms["uc_ohm"], "u_force_ohm": u_force, "uc_mp_ohm": uc, "U_mp_ohm": 2 * uc}


# ---------------------------------------------------------------------------
# MET-08: actuator drift detected on the daily master part
# ---------------------------------------------------------------------------
def spc_drift_experiment(
    rng, days=90, baseline_days=20, drift_start=40, drift_per_day=-0.005, reps=5
):
    master = make_part(ContactParams(r0_ohm=90.0), rng, "MASTER-OK")
    act = ForceActuator()
    daily, forces = [], []
    for d in range(days):
        scale = 1.0 + (drift_per_day * (d - drift_start) if d >= drift_start else 0.0)
        f_set = act.set_force_n * scale
        forces.append(f_set)
        vals = [measure_pressed(master, max(rng.normal(f_set, act.sd_n), 0.0)) for _ in range(reps)]
        daily.append(float(np.mean(vals)))
    lim = imr_limits(daily[:baseline_days])
    alarms = out_of_control(daily, lim)
    after = [int(a) for a in alarms if a >= drift_start]
    first = after[0] if after else None
    return {
        "daily": np.array(daily),
        "forces": np.array(forces),
        "limits": lim,
        "first_alarm_day": first,
        "force_at_alarm_n": forces[first] if first is not None else None,
        "false_alarms_before_drift": [int(a) for a in alarms if a < drift_start],
    }


def spc_robustness(seeds: int = 200, base_seed: int = 0, drift_per_day: float = -0.005) -> dict:
    """Repeat the SPC study over many seeds: one seed gives one alarm day, not a guarantee."""
    first, false_runs, missed = [], 0, 0
    for k in range(seeds):
        r = spc_drift_experiment(np.random.default_rng(base_seed + k), drift_per_day=drift_per_day)
        if r["false_alarms_before_drift"]:
            false_runs += 1
        if r["first_alarm_day"] is None:
            missed += 1
        else:
            first.append(r["first_alarm_day"])
    p5, p50, p95 = (float(np.percentile(first, q)) for q in (5, 50, 95)) if first else (None,) * 3
    return {
        "seeds": seeds,
        "drift_per_day": drift_per_day,
        "first_alarm_p5": p5,
        "first_alarm_median": p50,
        "first_alarm_p95": p95,
        "runs_with_false_alarm_pct": 100.0 * false_runs / seeds,
        "runs_without_alarm_pct": 100.0 * missed / seeds,
    }


def contact_curves(lot: LotParams | None = None, n=6, rng=None):
    lot = lot or LotParams()
    rng = rng or np.random.default_rng(0)
    forces = np.linspace(0.31, 5.0, 200)
    curves = []
    for p in sample_lot(lot, n, rng):
        c = replace(p)
        curves.append([c.r0_ohm * (f / F_REF_N) ** (-c.n) + c.rs_ohm for f in forces])
    return forces, np.array(curves)
