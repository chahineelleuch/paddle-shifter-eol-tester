"""EOL test sequence (requirements EOL-01..04, EOL-06..08, EOL-10).

The station only talks CAN/UDS and asks a human (or an actuator) to press keys through a
``Prompter``. In simulation the prompter drives the virtual operator; on a real station it
would display the instruction on the operator screen or command the actuator.

Verdicts written to the database (every run is recorded, EOL-06):

* ``PASS``    the part meets every limit;
* ``FAIL``    the part is bad (limit, DTC, wrong software, invalid serial, no answer...);
* ``ERROR``   the test could not conclude (diagnostic error or status frames lost mid-test,
  label not written, internal error): the part must be re-tested, it is not judged;
* ``BLOCKED`` the station refused to test (master check missing, failed or other recipe).
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

import can
import udsoncan.exceptions as uds_exc

from ..core.decision import judge_pressed, judge_released
from ..protocol import Key
from .label import label_payload, write_label
from .recipe import Recipe
from .storage import MeasurementRow, Storage, now_iso
from .uds_client import StationLink

PASS, FAIL, ERROR, BLOCKED = "PASS", "FAIL", "ERROR", "BLOCKED"

# Exceptions raised by udsoncan / python-can when the dialogue breaks (udsoncan 1.2x has no
# common base class for them, so they are listed explicitly).
DIAGNOSTIC_ERRORS: tuple[type[BaseException], ...] = (
    uds_exc.NegativeResponseException,
    uds_exc.TimeoutException,
    uds_exc.InvalidResponseException,
    uds_exc.UnexpectedResponseException,
    can.CanError,
)

# Serial number read from the part: the part is not a trusted source, so the value is checked
# before it is used in a file name or a label (hypothesis on the format: H-10).
SERIAL_RE = re.compile(r"[A-Z0-9][A-Z0-9_-]{0,31}")
TESTER_PRESENT_PERIOD_S = 2.0

EXPECTED = {Key.UP: (True, False), Key.DOWN: (False, True)}
RELEASED = (False, False)


class Prompter(Protocol):
    name: str
    mode: str

    def press(self, key: Key) -> None: ...

    def release(self, key: Key) -> None: ...


class TestAborted(Exception):
    """The part is bad: stop with a recorded cause (verdict FAIL)."""


class TestError(Exception):
    """The test cannot conclude (verdict ERROR): communication lost, label not written."""


class StationBlocked(Exception):
    """The station refuses to test (verdict BLOCKED)."""


@dataclass
class TestResult:
    serial: str | None
    verdict: str
    fail_cause: str | None
    cycle_s: float
    measurements: list[MeasurementRow] = field(default_factory=list)
    run_id: int | None = None
    label_path: Path | None = None

    @property
    def passed(self) -> bool:
        return self.verdict == "PASS"

    def value(self, name: str) -> float:
        return next(m.value for m in self.measurements if m.name == name)


class EolStation:
    def __init__(
        self,
        link: StationLink,
        recipe: Recipe,
        storage: Storage,
        station_id: str = "EOL-01",
        label_dir: str | Path | None = None,
    ):
        self.link, self.recipe, self.db = link, recipe, storage
        self.station_id = station_id
        self.label_dir = Path(label_dir) if label_dir else None
        self._last_tester_present = 0.0

    # ---------------- helpers ----------------
    def _wait_status(self, wanted: tuple[bool, bool], what: str) -> None:
        stable_s = self.recipe.stable_ms / 1000
        start = time.perf_counter()
        deadline = start + self.recipe.step_timeout_s
        state: tuple[bool, bool] | None = None
        while time.perf_counter() < deadline:
            # silent = no valid PADDLE_STATUS for status_timeout_s (counted from the start of
            # this step at the earliest, since the first frame may not have arrived yet)
            silent_s = min(self.link.status.age(), time.perf_counter() - start)
            if silent_s > self.recipe.status_timeout_s:
                raise TestError(f"{what}: PADDLE_STATUS frames lost (module silent)")
            state, held = self.link.status.stable()
            if state is not None and state[0] and state[1]:
                raise TestAborted(f"{what}: UP and DOWN active together (crosstalk/short)")
            if state == wanted and held >= stable_s:
                return
            now = time.perf_counter()
            if now - self._last_tester_present >= TESTER_PRESENT_PERIOD_S:
                self.link.tester_present()
                self._last_tester_present = now
            time.sleep(0.005)
        raise TestAborted(f"{what}: timeout waiting for state {wanted}, last {state}")

    def _identify(self) -> tuple[str, str]:
        deadline = time.perf_counter() + self.recipe.identify_timeout_s
        while True:
            try:
                serial, sw = self.link.read(0xF18C), self.link.read(0xF195)
                break
            except uds_exc.TimeoutException as exc:
                if time.perf_counter() >= deadline:
                    raise TestAborted("no answer from module (CAN/UDS timeout)") from exc
        if not SERIAL_RE.fullmatch(serial):
            raise TestAborted(f"invalid serial number {serial!r}")
        return serial, sw

    # ---------------- sequence ----------------
    def run(self, prompter: Prompter, master_expected: str | None = None) -> TestResult:
        """Test one part. With ``master_expected`` ("PASS" or "FAIL"), the part is a master
        part: the daily gate is skipped and the result feeds the master-part check (EOL-08)."""
        t0 = time.perf_counter()
        self._last_tester_present = t0
        lim = self.recipe.limits
        rows: list[MeasurementRow] = []
        serial = sw = None
        cause: str | None = None
        unexpected: Exception | None = None
        extended = False
        try:
            if master_expected is None and self.recipe.masters_required:
                if not self.db.masters_ok_today(self.station_id, self.recipe.sha256):
                    raise StationBlocked("blocked: master check missing, failed or other recipe")
            serial, sw = self._identify()
            if master_expected is not None and self.recipe.master_serials:
                if serial not in self.recipe.master_serials:
                    raise StationBlocked(f"blocked: {serial} is not a registered master part")
            if sw != self.recipe.expected_sw_version:
                raise TestAborted(f"software version {sw} != {self.recipe.expected_sw_version}")
            dtcs = self.link.dtcs()
            if dtcs:
                raise TestAborted("DTC present: " + ", ".join(f"0x{d:06X}" for d in dtcs))
            self.link.client.change_session(3)
            extended = True

            self._wait_status(RELEASED, "rest")
            for key in Key:
                r, code = self.link.resistance(key)
                ok, why = judge_released(r, lim)
                rows.append(
                    MeasurementRow(
                        f"R_off_{key.value}", code, r, "ohm", None, None, lim.r_off_min_ohm, ok
                    )
                )
                if not ok:
                    raise TestAborted(f"{key.value} {why}")

            for key in Key:
                prompter.press(key)
                try:
                    self._wait_status(EXPECTED[key], f"press {key.value}")
                    r, code = self.link.resistance(key)
                finally:
                    prompter.release(key)
                ok, why = judge_pressed(r, lim)
                rows.append(
                    MeasurementRow(
                        f"R_on_{key.value}",
                        code,
                        r,
                        "ohm",
                        lim.r_on_usl_ohm,
                        lim.r_on_al_ohm,
                        None,
                        ok,
                    )
                )
                if not ok:
                    raise TestAborted(f"{key.value} {why}")
                self._wait_status(RELEASED, f"release {key.value}")
            verdict = PASS
        except StationBlocked as exc:
            verdict, cause = BLOCKED, str(exc)
        except TestAborted as exc:
            verdict, cause = FAIL, str(exc)
        except TestError as exc:
            verdict, cause = ERROR, str(exc)
        except DIAGNOSTIC_ERRORS as exc:  # NRC, timeout, malformed answer, CAN error mid-test
            verdict, cause = ERROR, f"diagnostic error: {type(exc).__name__}: {exc}"
        except Exception as exc:  # recorded first (EOL-06), then re-raised below
            verdict, cause, unexpected = ERROR, f"internal error: {type(exc).__name__}: {exc}", exc
        if extended:
            try:  # leave the module in its default session
                self.link.default_session()
            except DIAGNOSTIC_ERRORS:
                pass

        ts = now_iso()
        label_path = None
        if verdict == PASS and master_expected is None and self.label_dir is not None:
            # EOL-07: label only for PASS, written BEFORE the record so that a PASS in the
            # database always has a label
            assert serial is not None  # PASS implies a validated serial
            try:
                payload = label_payload(serial, self.recipe.part_number, ts, self.station_id)
                label_path = write_label(
                    self.label_dir / f"{serial}.svg", payload, serial, self.recipe.part_number
                )
            except OSError as exc:
                verdict, cause = ERROR, f"label not written: {exc}"

        result = TestResult(serial, verdict, cause, time.perf_counter() - t0, rows)
        result.label_path = label_path
        result.run_id = self.db.save_run(
            {
                "serial": serial,
                "part_number": self.recipe.part_number,
                "ts": ts,
                "station": self.station_id,
                "operator": prompter.name,
                "sw_version": sw,
                "recipe_id": self.recipe.recipe_id,
                "recipe_rev": self.recipe.revision,
                "recipe_hash": self.recipe.sha256,
                "mode": "master" if master_expected else prompter.mode,
                "verdict": verdict,
                "fail_cause": cause,
                "cycle_s": result.cycle_s,
            },
            rows,
        )
        if master_expected is not None:
            r_on = {m.name: m.value for m in rows if m.name.startswith("R_on_")}
            self.db.record_master_check(
                self.station_id,
                serial or "?",
                master_expected,
                verdict,
                run_id=result.run_id,
                r_up=r_on.get("R_on_UP"),
                r_down=r_on.get("R_on_DOWN"),
            )
        if unexpected is not None:
            raise unexpected
        return result

    def run_master(self, prompter: Prompter, expected: str) -> TestResult:
        """Daily master-part check (EOL-08): the master is really tested by the sequence."""
        if expected not in (PASS, FAIL):
            raise ValueError("expected must be 'PASS' or 'FAIL'")
        return self.run(prompter, master_expected=expected)
