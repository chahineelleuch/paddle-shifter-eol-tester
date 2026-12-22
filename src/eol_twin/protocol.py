"""Interface contract between the paddle module and the EOL station.

Both sides import this module: the simulated module (:mod:`eol_twin.dut`) and the station
(:mod:`eol_twin.station`). The station therefore never depends on the simulator. Everything
here is a project hypothesis (H-01, H-02 in docs/01): the real frame layout and DID numbers of
the module are unknown.

PADDLE_STATUS (fictitious, 8 bytes): byte0 bit0=UP bit1=DOWN, byte1 rolling counter,
bytes2-6 = 0, byte7 = sum(bytes0..6) & 0xFF.

Resistance DIDs: uint32, 0.1 ohm per LSB, 0xFFFFFFFF = open / out of range. A uint16 would
saturate at 6553.5 ohm, so a 20 kohm leak would read "open" (found by a test, docs/02).
"""

from __future__ import annotations

import math
import struct
from enum import Enum


class Key(str, Enum):
    UP = "UP"
    DOWN = "DOWN"


# ---- UDS data identifiers (0xF18C / 0xF195 standard, verify in ISO 14229-1; 0xFDxx fictitious)
DID_SERIAL = 0xF18C
DID_SW_VERSION = 0xF195
DID_R = {Key.UP: 0xFD01, Key.DOWN: 0xFD02}
DID_CODE = {Key.UP: 0xFD11, Key.DOWN: 0xFD12}

R_OPEN_RAW = 0xFFFFFFFF
R_LSB_OHM = 0.1


def encode_resistance(r_ohm: float) -> bytes:
    if not math.isfinite(r_ohm) or r_ohm / R_LSB_OHM >= R_OPEN_RAW:
        return struct.pack(">I", R_OPEN_RAW)
    return struct.pack(">I", round(r_ohm / R_LSB_OHM))


def decode_resistance(raw: bytes) -> float:
    v = struct.unpack(">I", raw)[0]
    return math.inf if v == R_OPEN_RAW else v * R_LSB_OHM


# ---- PADDLE_STATUS frame
def status_payload(up: bool, down: bool, counter: int) -> bytes:
    body = bytes([int(up) | (int(down) << 1), counter & 0xFF, 0, 0, 0, 0, 0])
    return body + bytes([sum(body) & 0xFF])


def parse_status_frame(data: bytes) -> tuple[bool, bool, int] | None:
    """Return (up, down, counter), or None when the length or checksum is wrong."""
    if len(data) != 8 or (sum(data[:7]) & 0xFF) != data[7]:
        return None
    return bool(data[0] & 1), bool(data[0] & 2), data[1]


def parse_status(data: bytes) -> tuple[bool, bool] | None:
    """Return (up, down), or None when the checksum is wrong."""
    st = parse_status_frame(data)
    return None if st is None else (st[0], st[1])
