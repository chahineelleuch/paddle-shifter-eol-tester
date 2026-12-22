"""Versioned test recipe (requirement EOL-05): limits live in YAML, hashed for traceability."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, replace
from pathlib import Path

import yaml

from ..core.decision import Limits


@dataclass(frozen=True)
class Recipe:
    recipe_id: str
    revision: int
    part_number: str
    expected_sw_version: str
    limits: Limits
    identify_timeout_s: float
    step_timeout_s: float
    stable_ms: float
    masters_required: bool
    sha256: str
    status_timeout_s: float = 0.2
    master_serials: tuple[str, ...] = ()

    def with_guard_band(self, u_ohm: float) -> Recipe:
        return replace(self, limits=replace(self.limits, guard_band_ohm=u_ohm))


def load_recipe(path: str | Path) -> Recipe:
    raw = Path(path).read_bytes()
    d = yaml.safe_load(raw)
    lim, seq = d["limits"], d["sequence"]
    masters = d.get("masters", {}) or {}
    recipe = Recipe(
        recipe_id=d["recipe_id"],
        revision=int(d["revision"]),
        part_number=d["part_number"],
        expected_sw_version=d["expected_sw_version"],
        limits=Limits(
            r_on_usl_ohm=float(lim["r_on_usl_ohm"]),
            r_off_min_ohm=float(lim["r_off_min_ohm"]),
            guard_band_ohm=float(lim.get("guard_band_ohm", 0.0)),
        ),
        identify_timeout_s=float(seq["identify_timeout_s"]),
        step_timeout_s=float(seq["step_timeout_s"]),
        stable_ms=float(seq["stable_ms"]),
        masters_required=bool(masters.get("required", True)),
        sha256=hashlib.sha256(raw).hexdigest(),
        status_timeout_s=float(seq.get("status_timeout_s", 0.2)),
        master_serials=tuple(str(s) for s in masters.get("serials", []) or []),
    )
    validate(recipe)
    return recipe


def validate(r: Recipe) -> None:
    """Reject a recipe that would make the sequence meaningless (AMDEC line 3)."""
    lim = r.limits
    errors = []
    if not lim.r_on_usl_ohm > 0:
        errors.append("r_on_usl_ohm must be > 0")
    if not 0 <= lim.guard_band_ohm < lim.r_on_usl_ohm:
        errors.append("guard_band_ohm must be in [0, r_on_usl_ohm)")
    if not lim.r_off_min_ohm > lim.r_on_usl_ohm:
        errors.append("r_off_min_ohm must be above r_on_usl_ohm")
    for name in ("identify_timeout_s", "step_timeout_s", "status_timeout_s"):
        if not getattr(r, name) > 0:
            errors.append(f"{name} must be > 0")
    if r.stable_ms < 0:
        errors.append("stable_ms must be >= 0")
    if errors:
        raise ValueError(f"invalid recipe {r.recipe_id}: " + "; ".join(errors))
