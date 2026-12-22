"""Carbon-pill contact model (requirement DUT-01, hypotheses H-06 / H-07).

A pressed carbon pill on a PCB track behaves like a force-dependent resistance:

    R_on(F) = R0 * (F / F_REF) ** (-n) + Rs        for F >= F_make
    R_on(F) = inf                                 for F <  F_make (contact open)

* R0  : resistance at the reference force F_REF (0.98 N = 100 gf), one value per part.
* n   : force exponent. Holm's contact theory gives 1/2 (plastic) and 1/3 (elastic);
        the real value for a given pill is unknown (0.5 is assumed).
* Rs  : series resistance of the PCB tracks (force independent).

No manufacturer data exists for these parameters: every default below is a project
hypothesis.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace

import numpy as np

F_REF_N = 0.98  # 100 gf, reference load used by keypad datasheets


@dataclass(frozen=True)
class ContactParams:
    """Parameters of one carbon-pill contact."""

    r0_ohm: float = 70.0  # resistance at F_REF (H-07: lot median)
    n: float = 0.5  # force exponent (H-06)
    rs_ohm: float = 2.0  # PCB track resistance
    f_make_n: float = 0.30  # below this force the pill does not touch the track

    def __post_init__(self) -> None:
        if self.r0_ohm <= 0 or self.rs_ohm < 0:
            raise ValueError("resistances must be positive")
        if not 0.0 < self.n <= 2.0:
            raise ValueError("force exponent n must be in (0, 2]")
        if self.f_make_n < 0:
            raise ValueError("f_make_n must be >= 0")


@dataclass
class CarbonContact:
    """One contact: static resistance as a function of force."""

    params: ContactParams = field(default_factory=ContactParams)

    def resistance(self, force_n: float) -> float:
        """Static resistance [ohm] at a given force [N]; ``inf`` when open."""
        p = self.params
        if force_n < p.f_make_n or force_n <= 0.0:
            return math.inf
        return p.r0_ohm * (force_n / F_REF_N) ** (-p.n) + p.rs_ohm


@dataclass(frozen=True)
class LotParams:
    """Statistical description of a production lot (H-07)."""

    r0_median_ohm: float = 70.0
    r0_sigma_log: float = 0.25  # standard deviation of ln(R0)
    n_mean: float = 0.5
    n_sd: float = 0.05
    rs_ohm: float = 2.0
    f_make_n: float = 0.30


def sample_lot(lot: LotParams, size: int, rng: np.random.Generator) -> list[ContactParams]:
    """Draw ``size`` contacts from the lot distribution (log-normal R0, clipped normal n)."""
    r0 = lot.r0_median_ohm * np.exp(rng.normal(0.0, lot.r0_sigma_log, size))
    n = np.clip(rng.normal(lot.n_mean, lot.n_sd, size), 0.2, 1.2)
    base = ContactParams(rs_ohm=lot.rs_ohm, f_make_n=lot.f_make_n)
    return [replace(base, r0_ohm=float(a), n=float(b)) for a, b in zip(r0, n, strict=True)]
