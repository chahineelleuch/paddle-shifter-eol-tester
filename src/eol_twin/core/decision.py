"""Pass/fail decision with guard band (requirement EOL-04).

The pressed resistance has a one-sided upper limit USL (H-04). With a guard band equal to
the expanded measurement-process uncertainty U (k = 2), the acceptance limit is

    AL = USL - U

so a part measured just below USL is rejected when the measurement cannot prove conformity
(ILAC-G8 "simple guarded acceptance", ~2.5 % max false-accept risk at the limit for w = U).
The released state must read at least R_off_min (H-05) — an open circuit reads ``inf``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Limits:
    r_on_usl_ohm: float = 150.0
    r_off_min_ohm: float = 100_000.0
    guard_band_ohm: float = 0.0  # U of the measurement process; 0 = simple acceptance

    def __post_init__(self) -> None:
        if self.guard_band_ohm < 0:
            raise ValueError("guard band must be >= 0")
        if self.guard_band_ohm >= self.r_on_usl_ohm:
            raise ValueError("guard band larger than the tolerance: measurement not capable")

    @property
    def r_on_al_ohm(self) -> float:
        """Acceptance limit for the pressed resistance."""
        return self.r_on_usl_ohm - self.guard_band_ohm


def judge_pressed(r_ohm: float, limits: Limits) -> tuple[bool, str]:
    if math.isnan(r_ohm):
        return False, "pressed: invalid reading"
    if math.isinf(r_ohm):
        return False, "pressed: contact open"
    if r_ohm > limits.r_on_al_ohm:
        return False, f"pressed: R_on {r_ohm:.1f} > AL {limits.r_on_al_ohm:.1f} ohm"
    return True, "ok"


def judge_released(r_ohm: float, limits: Limits) -> tuple[bool, str]:
    if math.isnan(r_ohm):
        return False, "released: invalid reading"
    if r_ohm < limits.r_off_min_ohm:
        return False, f"released: R_off {r_ohm:.0f} < {limits.r_off_min_ohm:.0f} ohm (leak/short)"
    return True, "ok"
