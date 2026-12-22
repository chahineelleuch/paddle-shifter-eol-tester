"""Logic of the simulated paddle module (requirements DUT-01..03, DUT-06, DUT-07).

This class has no CAN code: it is the "firmware" of the module, advanced by ``step(dt)``.
The CAN/UDS wrapper lives in :mod:`eol_twin.dut.node`.

Per key (UP, DOWN):
  force [N] -> carbon contact R(F) (+ fault models) -> ratiometric chain -> ADC code
  -> threshold with hysteresis -> debounce -> reported state
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from enum import Enum

import numpy as np

from ..core.chain import MeasurementChain
from ..core.contact import CarbonContact, ContactParams
from ..protocol import Key

__all__ = ["Key"]  # re-exported: Key is defined in the shared protocol module


class Fault(str, Enum):
    NONE = "none"
    HIGH_R = "high_r"  # R0 multiplied (defective contact, resistance too high)
    POLLUTED = "polluted"  # conductive leak in parallel with the contact
    SHORT = "short"  # track shorted: always ~0 ohm
    STUCK = "stuck"  # key mechanically held pressed
    NO_COMM = "no_comm"  # module does not answer on CAN (handled by the node)


DTC_STUCK = {Key.UP: 0x9A0101, Key.DOWN: 0x9A0201}  # fictitious 3-byte DTC numbers
DTC_STATUS_CONFIRMED = 0x09  # testFailed | confirmedDTC


@dataclass(frozen=True)
class ModuleConfig:
    serial: str = "SN00000001"
    sw_version: str = "PDL-1.0.0"
    detect_on_ohm: float = 2_000.0  # pressed when R_hat below this
    detect_off_ohm: float = 5_000.0  # released when R_hat above this (hysteresis)
    debounce_ms: float = 10.0
    bounce_ms: float = 3.0  # contact chatter after closure (simulated)
    n_avg_diag: int = 16  # conversions averaged for the UDS resistance reading
    high_r_factor: float = 3.0
    leak_ohm: float = 20_000.0
    short_ohm: float = 0.5


@dataclass
class _KeyState:
    contact: CarbonContact
    force_n: float = 0.0
    raw_pressed: bool = False
    reported: bool = False
    candidate_since_ms: float | None = None
    bounce_until_ms: float = -1.0
    fault: Fault = Fault.NONE


@dataclass
class PaddleModule:
    config: ModuleConfig = field(default_factory=ModuleConfig)
    chain: MeasurementChain = field(default_factory=MeasurementChain)
    contacts: dict[Key, ContactParams] | None = None
    rng: np.random.Generator = field(default_factory=lambda: np.random.default_rng(0))

    def __post_init__(self) -> None:
        params = self.contacts or {k: ContactParams() for k in Key}
        self.keys = {k: _KeyState(CarbonContact(params[k])) for k in Key}
        self.t_ms = 0.0
        self.dtcs: dict[int, int] = {}
        self.powered = False

    # ---------------- environment inputs ----------------
    def set_force(self, key: Key, force_n: float) -> None:
        ks = self.keys[key]
        was_closed = math.isfinite(ks.contact.resistance(ks.force_n))
        ks.force_n = max(force_n, 0.0)
        now_closed = math.isfinite(ks.contact.resistance(ks.force_n))
        if now_closed and not was_closed:
            ks.bounce_until_ms = self.t_ms + self.config.bounce_ms

    def inject(self, key: Key, fault: Fault) -> None:
        self.keys[key].fault = fault

    # ---------------- physics ----------------
    def true_resistance(self, key: Key) -> float:
        """Resistance seen by the ADC input, including fault models."""
        ks, c = self.keys[key], self.config
        if ks.fault is Fault.SHORT:
            return c.short_ohm
        force = max(ks.force_n, 1.0) if ks.fault is Fault.STUCK else ks.force_n
        r = ks.contact.resistance(force)
        if ks.fault is Fault.HIGH_R and math.isfinite(r):
            r = (r - ks.contact.params.rs_ohm) * c.high_r_factor + ks.contact.params.rs_ohm
        if ks.fault is Fault.POLLUTED:
            r = c.leak_ohm if math.isinf(r) else 1.0 / (1.0 / r + 1.0 / c.leak_ohm)
        # chatter right after closure: contact randomly open
        if self.t_ms < ks.bounce_until_ms and self.rng.random() < 0.5:
            return c.leak_ohm if ks.fault is Fault.POLLUTED else math.inf
        return r

    # ---------------- firmware ----------------
    def power_on(self) -> None:
        self.powered = True
        self.step(0.0)
        for k, ks in self.keys.items():
            if ks.raw_pressed:  # pressed at power-up -> stuck key
                self.dtcs[DTC_STUCK[k]] = DTC_STATUS_CONFIRMED
                ks.reported = True

    def step(self, dt_ms: float) -> None:
        self.t_ms += dt_ms
        c = self.config
        for ks_key, ks in self.keys.items():
            code = float(self.chain.sample_codes(self.true_resistance(ks_key), 1, self.rng)[0])
            r_hat = self.chain.code_to_ohm(code)
            if ks.raw_pressed:
                ks.raw_pressed = r_hat < c.detect_off_ohm
            else:
                ks.raw_pressed = r_hat < c.detect_on_ohm
            if ks.raw_pressed != ks.reported:
                if ks.candidate_since_ms is None:
                    ks.candidate_since_ms = self.t_ms
                elif self.t_ms - ks.candidate_since_ms >= c.debounce_ms:
                    ks.reported = ks.raw_pressed
                    ks.candidate_since_ms = None
            else:
                ks.candidate_since_ms = None

    def reported(self, key: Key) -> bool:
        return self.keys[key].reported

    def diag_resistance(self, key: Key) -> tuple[int, float]:
        """Averaged measurement served on UDS: (mean ADC code, resistance in ohm)."""
        n = self.config.n_avg_diag
        r_true = self.true_resistance(key)
        codes = self.chain.sample_codes(r_true, n, self.rng)
        mean_code = float(codes.mean())
        return round(mean_code), self.chain.code_to_ohm(mean_code)
