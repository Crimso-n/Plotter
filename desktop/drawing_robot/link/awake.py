"""Keep the computer from going to sleep while it feeds the plotter, or the phone from stopping the program."""
import ctypes
import sys
from contextlib import contextmanager

CONTINUOUS, SYSTEM = 0x80000000, 1


@contextmanager
def awake(stop):
    """The screen may still go dark. stop: called when the program is wiped away meanwhile, which only a phone does without asking it first."""
    _stay(stop)
    try:
        yield
    finally:
        _stay(None)


def before():
    """Before a drawing over the cable: a phone asks once whether the program may show that it goes on. During one that would lie over Stop."""
    if sys.platform == "android":
        from .phone import ask_for_sign
        ask_for_sign()


def _stay(stop):
    if sys.platform == "win32":             # it counts this for the thread that asks
        ctypes.windll.kernel32.SetThreadExecutionState(ctypes.c_uint(CONTINUOUS | SYSTEM if stop else CONTINUOUS))
    elif sys.platform == "android":
        from .phone import keep_going
        keep_going(stop)
