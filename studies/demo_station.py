"""End-to-end demo of the EOL station on the virtual CAN bus (no hardware needed).

    python studies/demo_station.py                      # good part + high contact R on DOWN
    python studies/demo_station.py --fault polluted --key UP

First the two registered master parts are really tested (daily check, EOL-08), then
two parts go through the full sequence (master-part gate, identification, DTC check,
R_off at rest, R_on per key with the guard-banded acceptance limit, SQLite record,
DataMatrix label for PASS only). Outputs go to out/demo/ (git-ignored).
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from eol_twin.actuation import ForceActuator
from eol_twin.core.contact import ContactParams
from eol_twin.dut.module import Fault, Key, ModuleConfig, PaddleModule
from eol_twin.simulation import SimulatedHands, virtual_line
from eol_twin.station.recipe import Recipe, load_recipe
from eol_twin.station.sequence import EolStation, TestResult
from eol_twin.station.storage import Storage

ROOT = Path(__file__).resolve().parents[1]
RECIPE = ROOT / "recipes" / "paddle_v1.yaml"
STATION = "EOL-01"
FAULTS = [f.value for f in Fault if f is not Fault.NONE]


MASTER_OK_R0 = 138.0  # about 140 ohm at 0.98 N: just below AL = 146.4 ohm
MASTER_NOK_R0 = 154.0  # about 156 ohm at 0.98 N: just above USL = 150 ohm


def make_module(
    serial: str, seed: int, fault: Fault = Fault.NONE, key: Key = Key.DOWN, r0: float = 70.0
):
    module = PaddleModule(
        config=ModuleConfig(serial=serial),
        contacts={k: ContactParams(r0_ohm=r0) for k in Key},
        rng=np.random.default_rng(seed),
    )
    if fault is not Fault.NONE:
        module.inject(key, fault)
    return module


def run_part(
    module, recipe: Recipe, db: Storage, label_dir: Path, seed: int, master: str | None = None
) -> TestResult:
    with virtual_line(module, timeout_s=0.5) as (node, link):
        hands = SimulatedHands(node, ForceActuator(), np.random.default_rng(seed))
        station = EolStation(link, recipe, db, STATION, label_dir=label_dir)
        return station.run_master(hands, master) if master else station.run(hands)


def report(title: str, res: TestResult) -> None:
    print(f"\n--- {title} ---")
    print(f"serial      : {res.serial}")
    for m in res.measurements:
        if m.name.startswith("R_on_"):
            status = "ok" if m.passed else "NOK"
            print(f"{m.name:<12}: {m.value:7.1f} ohm  ({status})")
    print(f"verdict     : {res.verdict}")
    print(f"fail cause  : {res.fail_cause or '-'}")
    print(f"cycle time  : {res.cycle_s:.2f} s")
    if res.passed:
        print(f"label       : {res.label_path}")


def main(argv: list[str] | None = None) -> tuple[TestResult, TestResult]:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--fault", choices=FAULTS, default=Fault.HIGH_R.value)
    ap.add_argument("--key", choices=[k.value for k in Key], default=Key.DOWN.value)
    ap.add_argument("--out", type=Path, default=ROOT / "out" / "demo")
    args = ap.parse_args(argv)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    recipe = load_recipe(RECIPE)
    lim = recipe.limits
    print(f"recipe      : {recipe.recipe_id} rev {recipe.revision} sha256 {recipe.sha256[:12]}")
    print(
        f"limits      : USL {lim.r_on_usl_ohm:.1f} - GB {lim.guard_band_ohm:.1f}"
        f" = AL {lim.r_on_al_ohm:.1f} ohm, R_off >= {lim.r_off_min_ohm:.0f} ohm"
    )

    db_path = out / "eol_demo.sqlite"
    db = Storage(db_path)
    try:
        labels = out / "labels"
        # daily interlock (EOL-08): the good master must pass and the bad master must fail
        m_ok = make_module("MASTER-OK-01", args.seed + 10, r0=MASTER_OK_R0)
        m_nok = make_module("MASTER-NOK-01", args.seed + 11, r0=MASTER_NOK_R0)
        report("master part, expected PASS", run_part(m_ok, recipe, db, labels, 10, "PASS"))
        report("master part, expected FAIL", run_part(m_nok, recipe, db, labels, 11, "FAIL"))
        print(f"masters ok  : {db.masters_ok_today(STATION, recipe.sha256)}")
        fault, key = Fault(args.fault), Key(args.key)
        good = run_part(make_module("SN00000001", args.seed), recipe, db, labels, args.seed)
        report("good part", good)
        bad_module = make_module("SN00000002", args.seed + 1, fault, key)
        bad = run_part(bad_module, recipe, db, labels, args.seed + 1)
        report(f"faulty part ({fault.value} on {key.value})", bad)
        print(f"\ndatabase    : {db_path}")
    finally:
        db.close()
    return good, bad


if __name__ == "__main__":
    main()
