"""Glue for simulations and tests: a virtual line = module node + station link + hands."""

from __future__ import annotations

import threading
import uuid
from contextlib import contextmanager

import numpy as np

from .actuation import ForceActuator, ManualOperator
from .dut.module import Key, PaddleModule
from .dut.node import ModuleNode
from .station.uds_client import StationLink


class SimulatedHands:
    """Prompter implementation: the virtual operator/actuator presses after its reaction time."""

    def __init__(
        self,
        node: ModuleNode,
        who: ManualOperator | ForceActuator,
        rng: np.random.Generator,
        time_scale: float = 1.0,
    ):
        self.node, self.who, self.rng = node, who, rng
        self.name = who.name
        self.mode = "actuator" if isinstance(who, ForceActuator) else "manual"
        self.time_scale = time_scale
        self.last_force: dict[Key, float] = {}
        self._timers: dict[Key, threading.Timer] = {}

    def press(self, key: Key) -> None:
        force = self.who.press_force(self.rng)
        self.last_force[key] = force

        def _do() -> None:
            with self.node.lock:
                self.node.module.set_force(key, force)

        t = threading.Timer(self.who.reaction_s * self.time_scale, _do)
        t.daemon = True  # never keeps the interpreter alive
        self._timers[key] = t
        t.start()

    def release(self, key: Key) -> None:
        t = self._timers.pop(key, None)
        if t is not None:
            t.cancel()  # a press still pending must not land after the release
            t.join()  # wait if it is running right now, so the release always comes last
        with self.node.lock:
            self.node.module.set_force(key, 0.0)


@contextmanager
def virtual_line(module: PaddleModule, timeout_s: float = 1.0):
    """Yield (node, link) connected on a private virtual CAN channel."""
    channel = f"line-{uuid.uuid4().hex[:8]}"
    with ModuleNode(module, channel) as node, StationLink(channel, timeout_s=timeout_s) as link:
        yield node, link
