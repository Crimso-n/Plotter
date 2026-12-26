"""How long moves take on the plotter: the speed planning of its firmware (Marlin 2.1, junction deviation), for all moves at once."""
import numpy as np

DEVIATION = .08                 # JUNCTION_DEVIATION_MM in the firmware
TOP_SPEED = 150                 # its highest speed, mm/s
SERVO = .3                      # it waits this long after telling the servo to move, s


def seconds(d, v, a, start, end, stop):
    """Time of each move. d: its length; v: its speed; a: acceleration; start, end: its direction where it begins and ends;
    stop: the machine stands still before it."""
    n = len(d)
    if not n:
        return np.zeros(0)
    cos = np.maximum(-(end[:-1] * start[1:]).sum(axis=1), -.999999)
    half = np.sqrt(np.maximum(.5 * (1 - cos), 0))
    corner = a * DEVIATION * half / (1 - half)
    small = (d[1:] < 1) & (cos < -.7071067812)              # short pieces of a curve: as fast as that curve allows
    corner = np.where(small, np.minimum(corner, d[1:] * a / np.maximum(np.arccos(np.clip(-cos, -1, 1)), .033)), corner)
    corner[cos > .999999] = .05 ** 2                        # straight back
    corner = np.minimum(corner, np.minimum(v[:-1], v[1:]) ** 2)
    corner[stop[1:]] = 0
    e = np.concatenate(([0], corner, [0]))                  # speed squared between the moves
    s = np.concatenate(([0], np.cumsum(2 * a * d)))
    e = np.minimum.accumulate((e + s)[::-1])[::-1] - s      # slow enough to brake for what follows
    e = np.maximum(np.minimum.accumulate(e - s) + s, 0)     # and no faster than it can have become
    e0, e1 = e[:-1], e[1:]
    top = np.minimum(v ** 2, (e0 + e1) / 2 + a * d)
    fast = np.sqrt(top)
    return (2 * fast - np.sqrt(e0) - np.sqrt(e1)) / a + np.maximum(d - (2 * top - e0 - e1) / (2 * a), 0) / fast
