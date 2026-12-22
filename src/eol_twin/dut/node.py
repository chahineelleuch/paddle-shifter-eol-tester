"""CAN node wrapping the simulated module (requirements DUT-04, DUT-05).

A background thread advances the module firmware with the real elapsed time, broadcasts
PADDLE_STATUS (periodic + on change) and serves UDS over ISO-TP.

Frame layout and DIDs: :mod:`eol_twin.protocol` (shared with the station).
"""

from __future__ import annotations

import threading
import time

import can

from ..protocol import parse_status, status_payload  # noqa: F401  (re-exported)
from ..transport.bus import PADDLE_STATUS_ID, UDS_REQ_ID, UDS_RESP_ID, isotp_stack, open_bus
from .module import Fault, Key, PaddleModule
from .uds_server import NRC_GENERAL_REJECT, UdsServer


class ModuleNode:
    def __init__(
        self,
        module: PaddleModule,
        channel: str,
        interface: str = "virtual",
        status_period_s: float = 0.020,
    ):
        self.module = module
        self.server = UdsServer(module)
        self.channel, self.interface = channel, interface
        self.status_period_s = status_period_s
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.lock = threading.Lock()  # guards module access from the actuation side
        self.errors: list[str] = []  # exceptions caught while serving UDS (diagnosis aid)

    def __enter__(self) -> ModuleNode:
        self.start()
        return self

    def __exit__(self, *exc) -> None:
        self.stop()

    @property
    def silent(self) -> bool:
        return any(ks.fault is Fault.NO_COMM for ks in self.module.keys.values())

    def start(self) -> None:
        self.bus = open_bus(self.channel, self.interface)
        self.notifier = can.Notifier(self.bus, [])
        self.stack = isotp_stack(self.bus, self.notifier, rxid=UDS_REQ_ID, txid=UDS_RESP_ID)
        self.stack.start()
        with self.lock:
            self.module.power_on()
        self._thread = threading.Thread(target=self._run, name="module-node", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)
        self.stack.stop()
        self.notifier.stop()
        self.bus.shutdown()

    def _run(self) -> None:
        last = time.perf_counter()
        last_tx = 0.0
        counter = 0
        prev = None
        while not self._stop.is_set():
            now = time.perf_counter()
            with self.lock:
                self.module.step((now - last) * 1000.0)
                state = (self.module.reported(Key.UP), self.module.reported(Key.DOWN))
            last = now
            if not self.silent:
                if state != prev or now - last_tx >= self.status_period_s:
                    msg = can.Message(
                        arbitration_id=PADDLE_STATUS_ID,
                        data=status_payload(*state, counter),
                        is_extended_id=False,
                    )
                    self.bus.send(msg)
                    counter, prev, last_tx = counter + 1, state, now
                req = self.stack.recv(block=False)
                if req:
                    with self.lock:
                        try:
                            resp = self.server.handle(bytes(req))
                        except Exception as exc:  # a firmware bug must not kill the node
                            self.errors.append(f"{type(exc).__name__}: {exc}")
                            resp = bytes([0x7F, req[0], NRC_GENERAL_REJECT])
                    if resp:
                        self.stack.send(resp)
            time.sleep(0.001)
