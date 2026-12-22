"""Minimal UDS server of the module (requirement DUT-05), transport independent.

``handle(request) -> response`` works on raw UDS payloads, so it is unit-tested without any
CAN bus. Supported services (ISO 14229-1):
  0x10 DiagnosticSessionControl (default 0x01, extended 0x03)
  0x22 ReadDataByIdentifier (one DID per request)
  0x19 ReadDTCInformation, sub-function 0x02 reportDTCByStatusMask
  0x14 ClearDiagnosticInformation (all groups)
  0x3E TesterPresent
DID numbers: 0xF18C / 0xF195 are standard identifiers (verify in ISO 14229-1);
0xFDxx are supplier-specific and fictitious.
"""

from __future__ import annotations

import struct

from ..protocol import (  # noqa: F401  (re-exported for tests and tools)
    DID_CODE,
    DID_R,
    DID_SERIAL,
    DID_SW_VERSION,
    R_LSB_OHM,
    R_OPEN_RAW,
    decode_resistance,
    encode_resistance,
)
from .module import Key, PaddleModule

NRC_GENERAL_REJECT = 0x10
NRC_SERVICE_NOT_SUPPORTED = 0x11
NRC_SUBFUNCTION_NOT_SUPPORTED = 0x12
NRC_INCORRECT_LENGTH = 0x13
NRC_REQUEST_OUT_OF_RANGE = 0x31
NRC_SERVICE_NOT_IN_SESSION = 0x7F


class UdsServer:
    def __init__(self, module: PaddleModule):
        self.module = module
        self.session = 0x01

    @staticmethod
    def _nrc(sid: int, code: int) -> bytes:
        return bytes([0x7F, sid, code])

    def handle(self, req: bytes) -> bytes | None:
        if not req:
            return None
        sid = req[0]
        if sid == 0x10:
            if len(req) != 2:
                return self._nrc(sid, NRC_INCORRECT_LENGTH)
            if req[1] not in (0x01, 0x03):
                return self._nrc(sid, NRC_SUBFUNCTION_NOT_SUPPORTED)
            self.session = req[1]
            return bytes([0x50, req[1], 0x00, 0x32, 0x01, 0xF4])  # P2=50 ms, P2*=5000 ms
        if sid == 0x3E:
            if len(req) != 2:
                return self._nrc(sid, NRC_INCORRECT_LENGTH)
            return None if req[1] & 0x80 else bytes([0x7E, 0x00])
        if sid == 0x22:
            return self._read_did(req)
        if sid == 0x19:
            if len(req) != 3:
                return self._nrc(sid, NRC_INCORRECT_LENGTH)
            if req[1] != 0x02:
                return self._nrc(sid, NRC_SUBFUNCTION_NOT_SUPPORTED)
            out = bytearray([0x59, 0x02, 0xFF])
            for dtc, status in sorted(self.module.dtcs.items()):
                if status & req[2]:
                    out += dtc.to_bytes(3, "big") + bytes([status])
            return bytes(out)
        if sid == 0x14:
            if len(req) != 4:
                return self._nrc(sid, NRC_INCORRECT_LENGTH)
            self.module.dtcs.clear()
            return bytes([0x54])
        return self._nrc(sid, NRC_SERVICE_NOT_SUPPORTED)

    def _read_did(self, req: bytes) -> bytes:
        if len(req) != 3:
            return self._nrc(0x22, NRC_INCORRECT_LENGTH)
        did = int.from_bytes(req[1:3], "big")
        m = self.module
        if did == DID_SERIAL:
            data = m.config.serial.encode("ascii")
        elif did == DID_SW_VERSION:
            data = m.config.sw_version.encode("ascii")
        elif did in DID_R.values() or did in DID_CODE.values():
            if self.session != 0x03:  # measurements only in extended session
                return self._nrc(0x22, NRC_SERVICE_NOT_IN_SESSION)
            key = next(k for k in Key if did in (DID_R[k], DID_CODE[k]))
            code, r = m.diag_resistance(key)
            data = encode_resistance(r) if did == DID_R[key] else struct.pack(">H", code)
        else:
            return self._nrc(0x22, NRC_REQUEST_OUT_OF_RANGE)
        return bytes([0x62]) + req[1:3] + data
