"""Failure paths of the station: every run is recorded with a verdict (EOL-06), even when the
dialogue with the module breaks in the middle of the test."""

import time
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from eol_twin.actuation import SIGMA_F_REQ_N, ForceActuator
from eol_twin.core.contact import ContactParams
from eol_twin.dut.module import Fault, Key, ModuleConfig, PaddleModule
from eol_twin.simulation import SimulatedHands, virtual_line
from eol_twin.station.label import label_svg
from eol_twin.station.recipe import load_recipe, validate
from eol_twin.station.sequence import BLOCKED, ERROR, FAIL, PASS, EolStation
from eol_twin.station.storage import MeasurementRow, Storage

RECIPE = Path(__file__).resolve().parents[1] / "recipes" / "paddle_v1.yaml"


def _module(r0=70.0, serial="SN00000001"):
    return PaddleModule(
        config=ModuleConfig(serial=serial),
        contacts={k: ContactParams(r0_ohm=r0) for k in Key},
        rng=np.random.default_rng(1),
    )


def _db_with_masters():
    db, sha = Storage(), load_recipe(RECIPE).sha256
    for serial, verdict in (("MASTER-OK-01", "PASS"), ("MASTER-NOK-01", "FAIL")):
        run_id = db.save_run({"ts": "x", "mode": "master", "recipe_hash": sha}, [])
        db.record_master_check("EOL-01", serial, verdict, verdict, run_id)
    return db


def _run_with(hands_cls, module, db=None, label_dir=None, recipe=RECIPE):
    db = db or _db_with_masters()
    with virtual_line(module, timeout_s=0.3) as (node, link):
        hands = hands_cls(node, ForceActuator(), np.random.default_rng(2), 0.1)
        res = EolStation(link, load_recipe(recipe), db, label_dir=label_dir).run(hands)
    return res, db


def _rows(db):
    sql = "SELECT verdict, fail_cause FROM test_run WHERE mode != 'master'"
    return db.con.execute(sql).fetchall()


class _SessionDropOnPress(SimulatedHands):
    """The module falls back to its default session during the press: the resistance read
    gets a negative response (NRC 0x7F), as after a module reset."""

    def press(self, key):
        with self.node.lock:
            self.node.server.session = 0x01
        super().press(key)


class _GoesSilentOnPress(SimulatedHands):
    """The module stops talking after identification (connector pulled out)."""

    def press(self, key):
        with self.node.lock:
            self.node.module.inject(Key.UP, Fault.NO_COMM)
        super().press(key)


def test_negative_response_mid_test_is_recorded_as_error():
    res, db = _run_with(_SessionDropOnPress, _module())
    assert res.verdict == ERROR and "NegativeResponse" in res.fail_cause
    assert _rows(db) == [(ERROR, res.fail_cause)]


def test_module_silent_after_identification_is_recorded_as_error():
    res, db = _run_with(_GoesSilentOnPress, _module())
    assert res.verdict == ERROR
    assert "PADDLE_STATUS" in res.fail_cause or "Timeout" in res.fail_cause
    assert len(_rows(db)) == 1 and res.serial == "SN00000001"


def test_hostile_serial_is_rejected_and_never_used_as_a_file_name(tmp_path):
    res, db = _run_with(SimulatedHands, _module(serial="../evil<x>"), label_dir=tmp_path / "l")
    assert res.verdict == FAIL and "invalid serial" in res.fail_cause
    assert not (tmp_path / "evil<x>.svg").exists() and not (tmp_path / "l").exists()


def test_non_ascii_serial_does_not_kill_the_module_node():
    res, _ = _run_with(SimulatedHands, _module(serial="SN\u00e9"))
    assert res.verdict in (FAIL, ERROR) and not res.passed
    assert "no answer" not in res.fail_cause  # the node kept answering


def test_shorted_track_fails_at_rest():
    m = _module()
    m.inject(Key.DOWN, Fault.SHORT)
    res, db = _run_with(SimulatedHands, m)
    assert res.verdict == FAIL and res.fail_cause.startswith(("rest", "DOWN", "DTC"))


def test_blocked_station_has_its_own_verdict():
    res, db = _run_with(SimulatedHands, _module(), db=Storage())
    assert res.verdict == BLOCKED and _rows(db)[0][0] == BLOCKED


def test_label_text_is_escaped():
    svg = label_svg("payload", "A<B&C", "PN")
    assert "A&lt;B&amp;C" in svg and "A<B" not in svg


def test_foreign_keys_are_enforced():
    import sqlite3

    db = Storage()
    db.save_run({"ts": "x"}, [MeasurementRow("R", 1, 1.0, "ohm", None, None, None, True)])
    with pytest.raises(sqlite3.IntegrityError), db.con:
        db.con.execute("INSERT INTO measurement (run_id, name) VALUES (999, 'orphan')")


def test_recipe_validation_rejects_meaningless_values():
    r = load_recipe(RECIPE)
    with pytest.raises(ValueError):
        validate(replace(r, step_timeout_s=0.0))
    with pytest.raises(ValueError):
        validate(replace(r, limits=replace(r.limits, guard_band_ohm=-1.0)))


def test_release_cancels_a_pending_press():
    m = _module()
    with virtual_line(m, timeout_s=0.3) as (node, _link):
        hands = SimulatedHands(node, ForceActuator(reaction_s=0.2), np.random.default_rng(0))
        hands.press(Key.UP)
        hands.release(Key.UP)  # before the reaction time
        time.sleep(0.3)
        with node.lock:
            assert node.module.keys[Key.UP].force_n == 0.0


# ---------- daily master-part check really tested (EOL-08) ----------
def _master_run(db, serial, r0, expected, recipe=RECIPE):
    with virtual_line(_module(r0=r0, serial=serial), timeout_s=0.3) as (node, link):
        hands = SimulatedHands(node, ForceActuator(), np.random.default_rng(3), 0.1)
        return EolStation(link, load_recipe(recipe), db).run_master(hands, expected)


def test_master_parts_open_the_gate_with_measured_values():
    db = Storage()
    assert _master_run(db, "MASTER-OK-01", 138.0, PASS).verdict == PASS
    assert _master_run(db, "MASTER-NOK-01", 154.0, FAIL).verdict == FAIL
    assert db.masters_ok_today("EOL-01", load_recipe(RECIPE).sha256)
    hist = db.master_history("EOL-01")
    assert len(hist) == 1 and 135.0 < hist[0][1] < 146.4
    res, _ = _run_with(SimulatedHands, _module(), db=db)
    assert res.passed


def test_bad_master_that_passes_keeps_the_station_blocked():
    db = Storage()
    _master_run(db, "MASTER-OK-01", 138.0, PASS)
    assert _master_run(db, "MASTER-NOK-01", 70.0, FAIL).verdict == PASS  # drifted station
    assert not db.masters_ok_today("EOL-01", load_recipe(RECIPE).sha256)


def test_unregistered_master_is_refused():
    db = Storage()
    assert _master_run(db, "SN00000001", 138.0, PASS).verdict == BLOCKED
    assert not db.masters_ok_today("EOL-01", load_recipe(RECIPE).sha256)


def test_latest_master_check_decides_during_the_day():
    db = _db_with_masters()  # morning check passed
    assert _run_with(SimulatedHands, _module(), db=db)[0].passed
    assert _master_run(db, "MASTER-NOK-01", 70.0, FAIL).verdict == PASS  # later: check failed
    assert _run_with(SimulatedHands, _module(), db=db)[0].verdict == BLOCKED
    assert _master_run(db, "MASTER-NOK-01", 154.0, FAIL).verdict == FAIL  # redone, good again
    assert _run_with(SimulatedHands, _module(), db=db)[0].passed


def test_recipe_change_requires_a_new_master_check(tmp_path):
    db = _db_with_masters()  # check made with the original recipe
    text, looser = RECIPE.read_text(encoding="utf-8"), tmp_path / "looser.yaml"
    looser.write_text(text.replace("r_on_usl_ohm: 150.0", "r_on_usl_ohm: 230.0"), encoding="utf-8")
    assert load_recipe(looser).limits.r_on_usl_ohm == 230.0
    args = {"db": db, "label_dir": tmp_path / "labels", "recipe": looser}
    res, _ = _run_with(SimulatedHands, _module(r0=212.0), **args)  # bad part, below 230 ohm
    assert res.verdict == BLOCKED and res.label_path is None
    # the check redone with this recipe finds the bad master good: still blocked
    assert _master_run(db, "MASTER-OK-01", 138.0, PASS, looser).verdict == PASS
    assert _master_run(db, "MASTER-NOK-01", 154.0, FAIL, looser).verdict == PASS
    assert _run_with(SimulatedHands, _module(r0=212.0), **args)[0].verdict == BLOCKED


# ---------- actuator repeatability and guard band (MET-06) ----------
def test_guard_band_is_computed_with_the_required_actuator_repeatability():
    from eol_twin import experiments as E

    assert ForceActuator().sd_n == SIGMA_F_REQ_N
    u_req = E.guard_band_ohm(np.random.default_rng(0))["U_mp_ohm"]
    assert load_recipe(RECIPE).limits.guard_band_ohm >= round(u_req, 1)
    # a looser actuator would need a wider guard band than the recipe has
    loose = E.guard_band_ohm(np.random.default_rng(0), actuator=ForceActuator(sd_n=0.05))
    assert loose["U_mp_ohm"] > load_recipe(RECIPE).limits.guard_band_ohm + 3.0
