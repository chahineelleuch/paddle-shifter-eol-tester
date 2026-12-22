import math
import time
import uuid

import numpy as np
import pytest

from eol_twin.core.adc import Adc, AdcParams
from eol_twin.core.chain import MeasurementChain
from eol_twin.core.contact import F_REF_N, ContactParams
from eol_twin.dut.module import DTC_STUCK, Fault, Key, ModuleConfig, PaddleModule
from eol_twin.dut.node import ModuleNode, parse_status, status_payload
from eol_twin.dut.uds_server import UdsServer, decode_resistance, encode_resistance
from eol_twin.station.uds_client import StationLink

IDEAL = MeasurementChain(adc=Adc(AdcParams(offset_lsb=0, gain_error=0, inl_lsb=0, noise_lsb_rms=0)))


def run(m, ms):
    for _ in range(int(ms)):
        m.step(1.0)


# ---------- module logic ----------
def test_press_is_reported_after_debounce_only():
    m = PaddleModule(config=ModuleConfig(debounce_ms=10, bounce_ms=0), chain=IDEAL)
    m.power_on()
    m.set_force(Key.UP, 2.0)
    run(m, 5)
    assert not m.reported(Key.UP)
    run(m, 10)
    assert m.reported(Key.UP) and not m.reported(Key.DOWN)
    m.set_force(Key.UP, 0.0)
    run(m, 15)
    assert not m.reported(Key.UP)


def test_bounce_is_filtered():
    m = PaddleModule(config=ModuleConfig(debounce_ms=10, bounce_ms=6), rng=np.random.default_rng(3))
    m.power_on()
    m.set_force(Key.DOWN, 2.0)
    run(m, 4)
    assert not m.reported(Key.DOWN)
    run(m, 30)
    assert m.reported(Key.DOWN)


def test_hysteresis_keeps_the_state_between_the_two_thresholds():
    contacts = {k: ContactParams(r0_ohm=1500.0) for k in Key}
    m = PaddleModule(config=ModuleConfig(bounce_ms=0), chain=IDEAL, contacts=contacts)
    c, light, firm = m.config, 0.30, F_REF_N  # about 2.7 kohm and 1.5 kohm
    m.power_on()
    m.set_force(Key.UP, light)
    assert c.detect_on_ohm < m.true_resistance(Key.UP) < c.detect_off_ohm
    run(m, 30)
    assert not m.reported(Key.UP)  # released: stays released between the thresholds
    m.set_force(Key.UP, firm)
    run(m, 30)
    assert m.reported(Key.UP)
    m.set_force(Key.UP, light)
    run(m, 30)
    assert m.reported(Key.UP)  # pressed: stays pressed at the same resistance


def test_stuck_key_raises_dtc_at_power_on():
    m = PaddleModule(chain=IDEAL)
    m.inject(Key.UP, Fault.STUCK)
    m.power_on()
    assert DTC_STUCK[Key.UP] in m.dtcs


def test_diag_resistance_matches_contact_model():
    m = PaddleModule(chain=IDEAL, contacts={k: ContactParams(r0_ohm=70, rs_ohm=2) for k in Key})
    m.set_force(Key.UP, F_REF_N)
    assert m.diag_resistance(Key.UP)[1] == pytest.approx(72.0, abs=0.2)
    assert math.isinf(m.diag_resistance(Key.DOWN)[1])


def test_fault_models():
    m = PaddleModule(chain=IDEAL, config=ModuleConfig(bounce_ms=0))
    m.inject(Key.UP, Fault.POLLUTED)
    assert m.diag_resistance(Key.UP)[1] == pytest.approx(20_000, rel=0.02)
    m.inject(Key.DOWN, Fault.SHORT)
    assert m.diag_resistance(Key.DOWN)[1] < 2.0
    m2 = PaddleModule(chain=IDEAL, config=ModuleConfig(bounce_ms=0))
    m2.set_force(Key.UP, F_REF_N)
    good = m2.true_resistance(Key.UP)
    m2.inject(Key.UP, Fault.HIGH_R)
    assert m2.true_resistance(Key.UP) > 2.5 * good - 10


# ---------- UDS server (transport independent) ----------
def test_uds_measurement_requires_extended_session():
    s = UdsServer(PaddleModule(chain=IDEAL))
    assert s.handle(bytes([0x22, 0xFD, 0x01])) == bytes([0x7F, 0x22, 0x7F])
    assert s.handle(bytes([0x10, 0x03]))[0] == 0x50
    assert s.handle(bytes([0x22, 0xFD, 0x01]))[:3] == bytes([0x62, 0xFD, 0x01])


def test_uds_unknown_did_and_service():
    s = UdsServer(PaddleModule())
    assert s.handle(bytes([0x22, 0x12, 0x34])) == bytes([0x7F, 0x22, 0x31])
    assert s.handle(bytes([0x31, 0x01])) == bytes([0x7F, 0x31, 0x11])


def test_uds_dtc_report_and_clear():
    m = PaddleModule(chain=IDEAL)
    m.inject(Key.DOWN, Fault.STUCK)
    m.power_on()
    s = UdsServer(m)
    resp = s.handle(bytes([0x19, 0x02, 0xFF]))
    assert resp[:3] == bytes([0x59, 0x02, 0xFF])
    assert resp[3:6] == DTC_STUCK[Key.DOWN].to_bytes(3, "big")
    assert s.handle(bytes([0x14, 0xFF, 0xFF, 0xFF])) == bytes([0x54])
    assert s.handle(bytes([0x19, 0x02, 0xFF])) == bytes([0x59, 0x02, 0xFF])


def test_resistance_encoding_roundtrip():
    assert decode_resistance(encode_resistance(87.34)) == pytest.approx(87.3)
    assert math.isinf(decode_resistance(encode_resistance(math.inf)))
    assert decode_resistance(encode_resistance(20_000.0)) == pytest.approx(20_000.0)
    assert math.isinf(decode_resistance(encode_resistance(1e9)))


def test_status_frame_checksum():
    assert parse_status(status_payload(True, False, 5)) == (True, False)
    bad = bytearray(status_payload(True, False, 5))
    bad[0] ^= 2
    assert parse_status(bytes(bad)) is None


# ---------- integration over the virtual CAN bus ----------
def test_station_reads_module_over_virtual_can():
    ch = f"t-{uuid.uuid4().hex[:8]}"
    m = PaddleModule(
        config=ModuleConfig(serial="SN12345678"),
        contacts={k: ContactParams(r0_ohm=70, rs_ohm=2) for k in Key},
    )
    with ModuleNode(m, ch) as node, StationLink(ch) as link:
        assert link.read(0xF18C) == "SN12345678"
        link.client.change_session(3)
        with node.lock:
            m.set_force(Key.UP, F_REF_N)
        time.sleep(0.1)
        r, code = link.resistance(Key.UP)
        assert r == pytest.approx(72.0, rel=0.05)
        assert 0 < code < 4095
        state, _ = link.status.stable()
        assert state == (True, False)
        assert link.dtcs() == []


def test_silent_module_times_out():
    import udsoncan.exceptions

    ch = f"t-{uuid.uuid4().hex[:8]}"
    m = PaddleModule()
    m.inject(Key.UP, Fault.NO_COMM)
    with ModuleNode(m, ch), StationLink(ch, timeout_s=0.3) as link:
        with pytest.raises(udsoncan.exceptions.TimeoutException):
            link.read(0xF18C)
        assert link.status.state is None
