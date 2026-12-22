"""Station-side UDS client (udsoncan over can-isotp) and PADDLE_STATUS listener."""

from __future__ import annotations

import math
import struct
import threading
import time

import can
import udsoncan
from udsoncan.client import Client
from udsoncan.connections import PythonIsoTpConnection

from ..protocol import (
    DID_CODE,
    DID_R,
    DID_SERIAL,
    DID_SW_VERSION,
    Key,
    decode_resistance,
    parse_status_frame,
)
from ..transport.bus import PADDLE_STATUS_ID, UDS_REQ_ID, UDS_RESP_ID, isotp_stack, open_bus


class _ResistanceCodec(udsoncan.DidCodec):
    def encode(self, value):  # not used by the station
        raise NotImplementedError

    def decode(self, payload: bytes) -> float:
        return decode_resistance(payload)

    def __len__(self) -> int:
        return 4


class _U16Codec(udsoncan.DidCodec):
    def encode(self, value):
        return struct.pack(">H", value)

    def decode(self, payload: bytes) -> int:
        return struct.unpack(">H", payload)[0]

    def __len__(self) -> int:
        return 2


class _AsciiAny(udsoncan.DidCodec):
    """Variable-length ASCII (last DID of a response)."""

    def encode(self, value):
        return value.encode("ascii")

    def decode(self, payload: bytes) -> str:
        # never raise here: a non-ASCII byte becomes U+FFFD and the serial check rejects it
        return payload.decode("ascii", errors="replace")

    def __len__(self) -> int:
        raise udsoncan.DidCodec.ReadAllRemainingData


class StatusListener(can.Listener):
    """Keeps the last decoded PADDLE_STATUS, when it changed, and when it was last received.

    ``stable()`` reports how long the state has been held; ``age()`` reports how long ago the
    last valid frame arrived, so a silent module is not mistaken for a stable one. Gaps in the
    rolling counter are counted as lost frames.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.state: tuple[bool, bool] | None = None
        self.since = time.perf_counter()
        self.last_rx: float | None = None
        self.bad_checksums = 0
        self.lost_frames = 0
        self._counter: int | None = None

    def on_message_received(self, msg: can.Message) -> None:
        if msg.arbitration_id != PADDLE_STATUS_ID:
            return
        frame = parse_status_frame(bytes(msg.data))
        with self._lock:
            if frame is None:
                self.bad_checksums += 1
                return
            up, down, counter = frame
            if self._counter is not None and counter != (self._counter + 1) & 0xFF:
                self.lost_frames += (counter - self._counter - 1) & 0xFF
            self._counter = counter
            now = time.perf_counter()
            st = (up, down)
            if st != self.state:
                self.state, self.since = st, now
            self.last_rx = now

    def stable(self) -> tuple[tuple[bool, bool] | None, float]:
        with self._lock:
            return self.state, time.perf_counter() - self.since

    def age(self) -> float:
        """Seconds since the last valid PADDLE_STATUS frame (inf if none yet)."""
        with self._lock:
            return math.inf if self.last_rx is None else time.perf_counter() - self.last_rx


class StationLink:
    """Opens the station's CAN connection: UDS client + status listener."""

    def __init__(self, channel: str, interface: str = "virtual", timeout_s: float = 1.0):
        self.channel, self.interface, self.timeout_s = channel, interface, timeout_s

    def __enter__(self) -> StationLink:
        self.bus = open_bus(self.channel, self.interface)
        self.status = StatusListener()
        self.notifier = can.Notifier(self.bus, [self.status])
        self.stack = isotp_stack(self.bus, self.notifier, rxid=UDS_RESP_ID, txid=UDS_REQ_ID)
        cfg = dict(udsoncan.configs.default_client_config)
        cfg["data_identifiers"] = {
            DID_SERIAL: _AsciiAny(),
            DID_SW_VERSION: _AsciiAny(),
            **{DID_R[k]: _ResistanceCodec() for k in Key},
            **{DID_CODE[k]: _U16Codec() for k in Key},
        }
        cfg["request_timeout"] = self.timeout_s
        self.client = Client(PythonIsoTpConnection(self.stack), config=cfg)
        self.client.open()
        return self

    def __exit__(self, *exc) -> None:
        self.client.close()
        self.notifier.stop()
        self.bus.shutdown()

    def read(self, did: int):
        return self.client.read_data_by_identifier(did).service_data.values[did]

    def resistance(self, key: Key) -> tuple[float, int]:
        return self.read(DID_R[key]), self.read(DID_CODE[key])

    def tester_present(self) -> None:
        """Keep the extended session alive (S3 timer on a real ECU, verify in ISO 14229-2)."""
        self.client.tester_present()

    def default_session(self) -> None:
        self.client.change_session(1)

    def dtcs(self) -> list[int]:
        resp = self.client.get_dtc_by_status_mask(0xFF)
        return [d.id for d in resp.service_data.dtcs]
