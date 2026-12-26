"""Keep the computer from going to sleep while it feeds the plotter."""
import ctypes
import sys
from contextlib import contextmanager

CONTINUOUS, SYSTEM = 0x80000000, 1


@contextmanager
def awake():
    """Windows counts this for the thread that asks. The screen may still go dark."""
    windows = sys.platform == "win32"
    if windows:
        ctypes.windll.kernel32.SetThreadExecutionState(ctypes.c_uint(CONTINUOUS | SYSTEM))
    try:
        yield
    finally:
        if windows:
            ctypes.windll.kernel32.SetThreadExecutionState(ctypes.c_uint(CONTINUOUS))
