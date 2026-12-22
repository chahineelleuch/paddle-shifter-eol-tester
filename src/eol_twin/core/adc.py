"""Behavioural model of the module's SAR ADC (requirement DUT-02).

The ADC is ratiometric: its reference is the same VDD that feeds the pull-up resistor,
so the input is expressed as a ratio x = V_in / V_ref in [0, 1].

    code = round( 2**bits * x * (1 + gain_error) + offset + INL(x) + noise )

The INL is modelled as a symmetric bow, INL(x) = inl_lsb * sin(pi * x), which is a common
first-order shape. All default values are ILLUSTRATIVE project assumptions, not taken from
any datasheet: when moving to real hardware, replace them with the chosen MCU's figures
(verify in datasheet).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class AdcParams:
    bits: int = 12
    offset_lsb: float = 2.0  # illustrative
    gain_error: float = 0.002  # relative, illustrative (0.2 %)
    inl_lsb: float = 2.0  # bow amplitude, illustrative
    noise_lsb_rms: float = 0.7  # input-referred, illustrative

    @property
    def full_scale(self) -> int:
        return 2**self.bits

    @property
    def max_code(self) -> int:
        return self.full_scale - 1


@dataclass(frozen=True)
class Adc:
    params: AdcParams = AdcParams()

    def ideal_code(self, x: np.ndarray | float) -> np.ndarray:
        """Error-free transfer function (before rounding), useful for tests."""
        return np.asarray(x, dtype=float) * self.params.full_scale

    def convert(self, x: np.ndarray | float, rng: np.random.Generator | None = None) -> np.ndarray:
        """Convert ratio(s) ``x`` to integer code(s), clipped to [0, max_code]."""
        p = self.params
        x = np.clip(np.asarray(x, dtype=float), 0.0, 1.0)
        analog = (
            p.full_scale * x * (1.0 + p.gain_error) + p.offset_lsb + p.inl_lsb * np.sin(np.pi * x)
        )
        if rng is not None and p.noise_lsb_rms > 0:
            analog = analog + rng.normal(0.0, p.noise_lsb_rms, size=analog.shape)
        return np.clip(np.rint(analog), 0, p.max_code).astype(int)
