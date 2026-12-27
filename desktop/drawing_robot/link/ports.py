"""The serial ports of a computer."""
import os
import sys

import serial
from serial.tools import list_ports

from .job import Problem

NAMED = True                    # a port has a name that people know, like COM5
LOST = (OSError, serial.SerialException)        # what a port raises when its cable is pulled out
MAKER = 0x0483                  # USB number of the board's chip maker (ST)


def ports():
    """[(name, what it is, whether it looks like the plotter)] of the serial ports there now, likely ones first."""
    out = {p.device: ((p.description or "").replace(f"({p.device})", "").strip(), p.vid == MAKER) for p in list_ports.comports()}
    for name in _registered():
        out.setdefault(name, ("", False))
    return sorted(((n, *v) for n, v in out.items()), key=lambda p: (not p[2], len(p[0]), p[0]))


def present(name):
    """Whether this port is there. Quick enough to ask every second."""
    return name.upper() in _registered() if sys.platform == "win32" else os.path.exists(name)


def _registered():
    """Names of the serial ports in Windows' own list."""
    if sys.platform != "win32":
        return []
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DEVICEMAP\SERIALCOMM") as k:
            return [str(winreg.EnumValue(k, i)[1]).upper() for i in range(winreg.QueryInfoKey(k)[1])]
    except OSError:                                         # no port at all: Windows has no list then
        return []


def open_port(name, baud):
    try:
        return serial.Serial(name, baud, timeout=.05, write_timeout=5)
    except (OSError, ValueError) as e:
        if "PermissionError" in str(e) or getattr(e, "errno", None) in (11, 13, 16):
            raise Problem(f"{name} is in use", "Close Pronterface, Arduino or any other program that uses it.") from None
        raise Problem(f"No plotter on {name}", "Check the cable and the power.") from None
