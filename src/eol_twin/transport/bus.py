"""CAN bus factory: virtual bus or real adapter (LOG-07).

``interface="virtual"`` is python-can's in-memory bus: every Bus opened on the same
``channel`` name in the same process sees the others' frames. To move to hardware, pass
e.g. ``interface="pcan"`` or ``"slcan"`` with the adapter's channel.
The Prompter and protocol.py must also be adapted (docs/02, section 8).
"""

from __future__ import annotations

import can
import isotp

UDS_REQ_ID = 0x7E0
UDS_RESP_ID = 0x7E8
PADDLE_STATUS_ID = 0x3A0

# ISO-TP timing tuned for a fast simulation; keep the defaults on real hardware.
ISOTP_PARAMS = {"stmin": 0, "blocksize": 0, "tx_padding": 0x00}


def open_bus(channel: str, interface: str = "virtual", **kwargs) -> can.BusABC:
    kwargs.setdefault("receive_own_messages", False)
    return can.Bus(interface=interface, channel=channel, **kwargs)


def isotp_stack(bus: can.BusABC, notifier: can.Notifier, rxid: int, txid: int):
    addr = isotp.Address(isotp.AddressingMode.Normal_11bits, rxid=rxid, txid=txid)
    return isotp.NotifierBasedCanStack(bus, notifier, address=addr, params=ISOTP_PARAMS)
