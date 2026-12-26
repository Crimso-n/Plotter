"""Curves as arcs: fewer, smoother moves than many short straight ones."""
import math

import numpy as np

CLOSE = .05                     # how far an arc may be from the points it replaces, mm
STRAIGHT = .03                  # and a straight move
LARGEST = 1000                  # radius from which a curve counts as straight
SWEEP = math.radians(330)


def fit(p):
    """Split a line into straight moves and arcs: [(number of its last point, centre from its first point or None, angle)]."""
    n = len(p)
    if n < 4:
        return [(i, None, 0) for i in range(1, n)]
    d = np.diff(p, axis=0)
    size = np.maximum(np.hypot(d[:, 0], d[:, 1]), 1e-9)
    turn = np.abs(np.arctan2(d[:-1, 0] * d[1:, 1] - d[:-1, 1] * d[1:, 0], (d[:-1] * d[1:]).sum(axis=1)))
    # a corner: no arc through it can be close to both its sides
    corner = (turn > 1.2) | (turn * np.minimum(size[:-1], size[1:]) > 8 * CLOSE)
    out, a = [], 0
    for b in np.flatnonzero(corner).tolist() + [n - 2]:
        b += 1
        if b - a < 3:
            out += [(i, None, 0) for i in range(a + 1, b + 1)]
        else:
            _span(p, a, b, out)
        a = b
    return out


def _span(p, a, b, out):
    while a < b:
        line = _reach(lambda j: _straight(p[a:j + 1]), a, b, 1)[0]
        far, arc = _reach(lambda j: _arc(p[a:j + 1]), a, b, 3) if b - a >= 3 else (a, None)
        if arc and far > line:
            out.append((far, *arc))
            a = far
        else:
            out.append((line, None, 0))
            a = line


def _reach(ok, a, b, least):
    """The furthest end for which ok(end) holds, found by doubling the step, then halving it, and what it gave there."""
    good, got = a + least, ok(a + least)
    if not got:
        return a, None
    step = least
    while good < b:
        j = min(b, good + step)
        r = ok(j)
        if not r:
            break
        good, got, step = j, r, step * 2
    else:
        return good, got
    bad = j
    while bad - good > 1:
        j = (good + bad) // 2
        r = ok(j)
        if r:
            good, got = j, r
        else:
            bad = j
    return good, got


def _straight(q):
    if len(q) < 3:
        return True
    d = q[-1] - q[0]
    size = math.hypot(d[0], d[1])
    if size < 1e-9:
        return False
    v = q[1:-1] - q[0]
    along = (v[:, 0] * d[0] + v[:, 1] * d[1]) / size
    return bool((np.abs(v[:, 0] * d[1] - v[:, 1] * d[0]).max() <= STRAIGHT * size) and along.min() >= 0 and along.max() <= size
                and (len(along) < 2 or np.diff(along).min() >= 0))


def _arc(q):
    """(centre from the first point, angle) of an arc through both ends that is close to every point and to the middle of every
    piece between them, or None."""
    d = q[-1] - q[0]
    size = math.hypot(d[0], d[1])
    if size < .1:
        return None
    nx, ny = -d[1] / size, d[0] / size
    v = q[1:-1] - q[0] - d / 2
    off = v[:, 0] * nx + v[:, 1] * ny
    weight = float((off * off).sum())
    if weight < 1e-9:
        return None
    h = float(((v * v).sum(axis=1) - size * size / 4) @ off) / (2 * weight)
    if abs(h) > LARGEST:
        return None
    center = np.round([d[0] / 2 + nx * h, d[1] / 2 + ny * h], 2)
    r = math.hypot(center[0], center[1])
    if r < .1:
        return None
    o = q - q[0] - center
    if abs(math.hypot(o[-1, 0], o[-1, 1]) - r) > .02:
        return None
    mid = (o[1:] + o[:-1]) / 2
    if max(np.abs(np.hypot(o[:, 0], o[:, 1]) - r).max(), np.abs(np.hypot(mid[:, 0], mid[:, 1]) - r).max()) > CLOSE:
        return None
    step = np.arctan2(o[:-1, 0] * o[1:, 1] - o[:-1, 1] * o[1:, 0], (o[:-1] * o[1:]).sum(axis=1))
    if step.min() <= 0 <= step.max():                       # goes back on itself
        return None
    angle = float(step.sum())
    return (center, angle) if abs(angle) < SWEEP else None
