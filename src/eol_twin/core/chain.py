"""Ratiometric pull-up measurement chain inside the module (hypothesis H-03).

    VDD ── R_PU ──┬── ADC input (reference = VDD)
                  │
               R_contact
                  │
                 GND

    x = R / (R + R_PU)          (VDD cancels: ratiometric)
    R_hat = R_PU_nom * N / (2**bits - N)

Error sources kept in the model: actual R_PU (tolerance + temperature coefficient) versus
the nominal value used by the firmware, and every ADC error of :mod:`eol_twin.core.adc`.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from .adc import Adc


@dataclass(frozen=True)
class DividerParams:
    r_pu_nom_ohm: float = 1000.0
    r_pu_tol: float = 0.01  # +/- tolerance (uniform), illustrative 1 % part
    r_pu_tcr_ppm: float = 100.0  # ppm/°C, illustrative
    t_ref_c: float = 25.0


@dataclass
class MeasurementChain:
    """One module's measurement chain with its *actual* (drawn) pull-up value."""

    divider: DividerParams = field(default_factory=DividerParams)
    adc: Adc = field(default_factory=Adc)
    r_pu_actual_ohm: float | None = None  # None -> nominal (ideal part)
    temp_c: float = 25.0

    @classmethod
    def draw(
        cls, rng: np.random.Generator, divider: DividerParams | None = None, adc: Adc | None = None
    ) -> MeasurementChain:
        """Draw a module with a random pull-up inside its tolerance band."""
        d = divider or DividerParams()
        r = d.r_pu_nom_ohm * (1.0 + rng.uniform(-d.r_pu_tol, d.r_pu_tol))
        return cls(divider=d, adc=adc or Adc(), r_pu_actual_ohm=r)

    @property
    def r_pu_ohm(self) -> float:
        d = self.divider
        base = self.r_pu_actual_ohm if self.r_pu_actual_ohm is not None else d.r_pu_nom_ohm
        return base * (1.0 + d.r_pu_tcr_ppm * 1e-6 * (self.temp_c - d.t_ref_c))

    def ratio(self, r_ohm: float) -> float:
        if math.isinf(r_ohm):
            return 1.0
        return r_ohm / (r_ohm + self.r_pu_ohm)

    def sample_codes(self, r_ohm: float, n: int, rng: np.random.Generator | None) -> np.ndarray:
        return self.adc.convert(np.full(n, self.ratio(r_ohm)), rng)

    def code_to_ohm(self, code: float) -> float:
        """Firmware conversion with the NOMINAL pull-up; ``inf`` at or above max code."""
        fs = self.adc.params.full_scale
        if code >= self.adc.params.max_code:
            return math.inf
        code = max(code, 0.0)
        return self.divider.r_pu_nom_ohm * code / (fs - code)

    def measure(
        self, r_ohm: float, rng: np.random.Generator | None, n_avg: int = 16
    ) -> tuple[float, float]:
        """Average ``n_avg`` conversions; return (mean code, resistance in ohm)."""
        mean_code = float(self.sample_codes(r_ohm, n_avg, rng).mean())
        return mean_code, self.code_to_ohm(mean_code)


def resolution_ohm_per_lsb(r_ohm: float, r_pu_ohm: float = 1000.0, bits: int = 12) -> float:
    """dR/dN = (R + R_PU)^2 / (R_PU * 2^bits)  (analysis for requirement MET-01)."""
    return (r_ohm + r_pu_ohm) ** 2 / (r_pu_ohm * 2**bits)
