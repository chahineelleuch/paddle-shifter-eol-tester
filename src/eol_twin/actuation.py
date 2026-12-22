"""Who presses the paddle (requirement EOL-09, hypothesis H-08).

* ManualOperator: each operator has a personal mean force and a press-to-press spread
  (log-normal, so forces stay positive). This is the factor studied in MET-05/06.
* ForceActuator: force-controlled actuator with a small set-point spread.

Default numbers are hypotheses (no study of real operators' press forces was found).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class ManualOperator:
    name: str = "op1"
    mean_force_n: float = 2.0  # H-08: personal habit
    cv: float = 0.35  # press-to-press coefficient of variation
    reaction_s: float = 0.4  # delay before pressing after the prompt

    def press_force(self, rng: np.random.Generator) -> float:
        sigma = np.sqrt(np.log(1 + self.cv**2))
        mu = np.log(self.mean_force_n) - sigma**2 / 2  # keeps the arithmetic mean
        return float(rng.lognormal(mu, sigma))


# Actuator force repeatability required by MET-06. The recipe guard band (3.6 ohm, docs/03
# section 4) is computed with it: a looser actuator needs a wider guard band.
SIGMA_F_REQ_N = 0.02


@dataclass(frozen=True)
class ForceActuator:
    name: str = "actuator"
    set_force_n: float = 0.98  # test at the specification load (H-04)
    sd_n: float = SIGMA_F_REQ_N
    reaction_s: float = 0.2

    def press_force(self, rng: np.random.Generator) -> float:
        return float(max(rng.normal(self.set_force_n, self.sd_n), 0.0))
