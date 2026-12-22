from pathlib import Path

import numpy as np
import pytest

from eol_twin.actuation import ForceActuator, ManualOperator
from eol_twin.core.contact import ContactParams
from eol_twin.dut.module import Fault, Key, ModuleConfig, PaddleModule
from eol_twin.simulation import SimulatedHands, virtual_line
from eol_twin.station.label import label_payload, label_svg
from eol_twin.station.recipe import load_recipe
from eol_twin.station.sequence import EolStation
from eol_twin.station.storage import Storage

RECIPE = Path(__file__).resolve().parents[1] / "recipes" / "paddle_v1.yaml"


def _module(r0=70.0, serial="SN00000001", **cfg):
    return PaddleModule(
        config=ModuleConfig(serial=serial, **cfg),
        contacts={k: ContactParams(r0_ohm=r0) for k in Key},
        rng=np.random.default_rng(1),
    )


def _db_with_masters(station="EOL-01"):
    db, sha = Storage(), load_recipe(RECIPE).sha256
    for serial, verdict in (("MASTER-OK-01", "PASS"), ("MASTER-NOK-01", "FAIL")):
        run_id = db.save_run({"ts": "x", "mode": "master", "recipe_hash": sha}, [])
        db.record_master_check(station, serial, verdict, verdict, run_id)
    return db


def _run(module, db=None, who=None, label_dir=None):
    db = db or _db_with_masters()
    recipe = load_recipe(RECIPE)
    with virtual_line(module, timeout_s=0.3) as (node, link):
        hands = SimulatedHands(node, who or ForceActuator(), np.random.default_rng(2), 0.1)
        station = EolStation(link, recipe, db, label_dir=label_dir)
        return station.run(hands), db


# ---------- recipe / storage / label ----------
def test_recipe_loads_and_hashes():
    r = load_recipe(RECIPE)
    assert r.limits.r_on_usl_ohm == 150.0 and len(r.sha256) == 64
    assert r.with_guard_band(5.0).limits.r_on_al_ohm == 145.0


def test_masters_gate_needs_good_and_bad_master():
    db = Storage()
    run_id = db.save_run({"ts": "x", "mode": "master", "recipe_hash": "A"}, [])
    db.record_master_check("EOL-01", "M1", "PASS", "PASS", run_id)
    assert not db.masters_ok_today("EOL-01", "A")
    db.record_master_check("EOL-01", "M2", "FAIL", "FAIL", run_id)
    assert db.masters_ok_today("EOL-01", "A")
    assert not db.masters_ok_today("EOL-02", "A")


def test_label_contains_serial_and_is_svg():
    payload = label_payload("SN1", "PN", "2026-12-20T10:00:00", "EOL-01")
    assert "S:SN1" in payload and payload.endswith("R:PASS")
    assert label_svg(payload, "SN1", "PN").startswith("<svg")


# ---------- full sequence over virtual CAN ----------
def test_good_part_passes_and_gets_label(tmp_path):
    res, db = _run(_module(), label_dir=tmp_path)
    assert res.passed, res.fail_cause
    assert res.serial == "SN00000001"
    assert res.value("R_on_UP") == pytest.approx(72.0, rel=0.05)  # 70 + 2 ohm at 0.98 N
    assert res.label_path and res.label_path.exists()
    rows = db.con.execute("SELECT verdict, recipe_hash FROM test_run ORDER BY id DESC").fetchall()
    assert rows[0][0] == "PASS" and len(rows[0][1]) == 64
    assert db.con.execute("SELECT COUNT(*) FROM measurement").fetchone()[0] == 4


def test_high_resistance_part_fails_without_label(tmp_path):
    res, _ = _run(_module(r0=200.0), label_dir=tmp_path)
    assert not res.passed and "R_on" in res.fail_cause
    assert res.label_path is None and not list(tmp_path.iterdir())


def test_high_resistance_contact_fault_fails():
    m = _module(r0=70.0)
    m.inject(Key.DOWN, Fault.HIGH_R)
    res, _ = _run(m)
    assert not res.passed and res.fail_cause.startswith("DOWN pressed")


def test_polluted_track_fails_at_rest():
    m = _module()
    m.inject(Key.UP, Fault.POLLUTED)
    res, _ = _run(m)
    assert not res.passed and "R_off" in res.fail_cause


def test_stuck_key_fails_on_dtc():
    m = _module()
    m.inject(Key.UP, Fault.STUCK)
    res, _ = _run(m)
    assert not res.passed and "DTC" in res.fail_cause


def test_silent_module_fails_identification():
    m = _module()
    m.inject(Key.UP, Fault.NO_COMM)
    res, _ = _run(m)
    assert not res.passed and "no answer" in res.fail_cause and res.serial is None


def test_station_blocked_without_master_check():
    res, db = _run(_module(), db=Storage())
    assert not res.passed and res.fail_cause.startswith("blocked")


def test_operator_who_never_presses_times_out():
    lazy = ManualOperator(name="lazy", reaction_s=100.0)
    m = _module()
    recipe = load_recipe(RECIPE)
    from dataclasses import replace

    recipe = replace(recipe, step_timeout_s=0.3)
    with virtual_line(m, timeout_s=0.3) as (node, link):
        st = EolStation(link, recipe, _db_with_masters())
        res = st.run(SimulatedHands(node, lazy, np.random.default_rng(0)))
    assert not res.passed and "timeout" in res.fail_cause


class _BothKeys(SimulatedHands):
    """Faulty part simulation: pressing UP also closes DOWN (track short)."""

    def press(self, key):
        with self.node.lock:
            for k in Key:
                self.node.module.set_force(k, 2.0)

    def release(self, key):
        with self.node.lock:
            for k in Key:
                self.node.module.set_force(k, 0.0)


def test_crosstalk_between_keys_fails():  # EOL-02
    m = _module()
    with virtual_line(m, timeout_s=0.3) as (node, link):
        st = EolStation(link, load_recipe(RECIPE), _db_with_masters())
        res = st.run(_BothKeys(node, ForceActuator(), np.random.default_rng(0)))
    assert not res.passed and "together" in res.fail_cause


def test_cycle_time_with_real_reaction_times():  # EOL-10, H-09: <= 15 s
    m = _module()
    with virtual_line(m, timeout_s=0.3) as (node, link):
        st = EolStation(link, load_recipe(RECIPE), _db_with_masters())
        res = st.run(SimulatedHands(node, ManualOperator(), np.random.default_rng(0)))
    assert res.passed and res.cycle_s < 15.0


def test_recipe_guard_band_matches_uncertainty_study():
    """The recipe guard band must cover U of the measurement process (docs/03 section 4)."""
    from eol_twin import experiments as E

    u = E.guard_band_ohm(np.random.default_rng(0))["U_mp_ohm"]
    gb = load_recipe(RECIPE).limits.guard_band_ohm
    assert u - 0.05 <= gb <= u + 0.5  # rounded to 0.1 ohm, never well below U
