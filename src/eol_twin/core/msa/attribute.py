"""Attribute agreement of the pass/fail decision (requirement MET-09).

Against a reference verdict (true conformity):
    effectiveness    = correct decisions / all decisions          (>= 90 %)
    miss rate        = bad parts accepted / bad-part decisions    (<= 2 %)
    false alarm rate = good parts rejected / good-part decisions  (<= 5 %)
Thresholds from a secondary "AIAG-style" source; verify against the AIAG MSA manual.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class AttributeResult:
    effectiveness: float
    miss_rate: float
    false_alarm_rate: float
    n: int

    @property
    def acceptable(self) -> bool:
        return (
            self.effectiveness >= 0.90 and self.miss_rate <= 0.02 and self.false_alarm_rate <= 0.05
        )


def attribute_agreement(truth_good, decided_good) -> AttributeResult:
    t = np.asarray(truth_good, dtype=bool)
    d = np.asarray(decided_good, dtype=bool)
    if t.shape != d.shape or t.size == 0:
        raise ValueError("truth and decisions must be non-empty and of equal shape")
    bad, good = ~t, t
    miss = float((d & bad).sum() / bad.sum()) if bad.any() else 0.0
    fa = float((~d & good).sum() / good.sum()) if good.any() else 0.0
    return AttributeResult(float((t == d).mean()), miss, fa, int(t.size))
