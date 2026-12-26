"""Curves as arcs: fewer, smoother moves than many short straight ones."""
import math

import numpy as np

CLOSE = .05                     # how far an arc may be from the points it replaces, mm
STRAIGHT = .03                  # and a straight move
LARGEST = 1000                  # radius from which a curve counts as straight
SWEEP = math.radians(330)


def fit(p, first, last, check=lambda: None):
    """Split lines into straight moves and arcs. p: points; first, last: the numbers of the points each line begins and ends with.

    For every move: the number of its last point, its centre from its first point, and its angle (0, and centre 0, 0: straight).
    A drawing has up to 10,000 lines, so all of them are worked on at once: the first move of each, then the second, and so on.
    """
    d = np.diff(p, axis=0)
    size = np.maximum(np.hypot(d[:, 0], d[:, 1]), 1e-9)
    turn = np.abs(np.arctan2(_cross(d[:-1], d[1:]), (d[:-1] * d[1:]).sum(axis=1)))
    # a corner: no arc through it can be close to both its sides
    stop = np.concatenate(([False], (turn > 1.2) | (turn * np.minimum(size[:-1], size[1:]) > 8 * CLOSE), [False]))
    stop[first] = stop[last] = True
    inside = np.zeros(len(p) + 1, int)
    np.add.at(inside, first, 1)
    np.add.at(inside, np.asarray(last) + 1, -1)
    stop = np.flatnonzero(stop & (np.cumsum(inside)[:-1] > 0))
    ends = np.zeros(len(p), bool)
    ends[last] = True
    a, b = stop[:-1], stop[1:]                              # from one corner to the next
    a, b = a[~ends[a]], b[~ends[a]]
    short = b - a < 3
    done = [(e := _numbers(a[short] + 1, b[short])[0], np.zeros((len(e), 3)))]
    a, b = a[~short], b[~short]
    while len(a):
        check()
        end = _reach(_straight, p, a, b, 1)[0]
        arc, how = np.zeros(len(a), int), np.zeros((len(a), 3))
        long = b - a >= 3
        arc[long], how[long] = _reach(_arc, p, a[long], b[long], 3)
        how[arc <= end] = 0
        end = np.maximum(end, arc)
        done.append((end, how))
        a, b = end[end < b], b[end < b]
    end, how = (np.concatenate(k) for k in zip(*done))
    k = np.argsort(end)
    return end[k], how[k, :2], how[k, 2]


def _cross(a, b):
    return a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]


def _numbers(a, b):
    """The whole numbers from a[0] to b[0], from a[1] to b[1] and so on in one row; where each of these begins in it, and how many it has."""
    n = b - a + 1
    s = np.cumsum(n) - n
    return np.arange(n.sum()) + np.repeat(a - s, n), s, n


def _reach(ok, p, a, b, least):
    """The furthest point up to b that one move from a can go to, found by doubling the step, then halving it, and what ok gave there.
    a itself if not even the `least` next points can be one move."""
    good, what = a.copy(), np.zeros((len(a), 3))
    bad, step = np.zeros(len(a), int), np.full(len(a), least)                   # bad: 0 as long as none is known
    on, j = np.arange(len(a)), a + least
    while len(on):
        yes, got = ok(p, a[on], j)
        good[on[yes]], what[on[yes]], bad[on[~yes]] = j[yes], got[yes], j[~yes]
        on = on[np.where(bad[on] == 0, good[on] < b[on], (good[on] > a[on]) & (bad[on] - good[on] > 1))]
        j = np.where(bad[on] == 0, np.minimum(b[on], good[on] + step[on]), (good[on] + bad[on]) // 2)
        step[on] *= 2
    return good, what


def _straight(p, a, b):
    """Whether the points between a and b lie on the straight line from a to b, one after the other."""
    i, s, n = _numbers(a, b)
    d = p[b] - p[a]
    size = np.maximum(np.hypot(d[:, 0], d[:, 1]), 1e-9)
    v, to = p[i] - np.repeat(p[a], n, axis=0), np.repeat(d / size[:, None], n, axis=0)
    along = (v * to).sum(axis=1)
    along[s + n - 1] = size
    on = np.diff(along, prepend=0)
    on[s] = 0
    ok = (np.maximum.reduceat(np.abs(_cross(v, to)), s) <= STRAIGHT) & (np.minimum.reduceat(on, s) >= 0) & (size > 1e-9)
    return ok | (n < 3), np.zeros((len(a), 3))


def _arc(p, a, b):
    """Whether there is an arc from a to b that is close to every point and to the middle of every piece between them; its centre from a
    and its angle."""
    i, s, n = _numbers(a, b)
    d = p[b] - p[a]
    size = np.hypot(d[:, 0], d[:, 1])
    side = np.stack((-d[:, 1], d[:, 0]), axis=1) / np.maximum(size, 1e-9)[:, None]
    q = p[i] - np.repeat(p[a], n, axis=0)
    v = q - np.repeat(d / 2, n, axis=0)
    off = (v * np.repeat(side, n, axis=0)).sum(axis=1)
    weight = np.add.reduceat(off * off, s)
    ok = (size >= .1) & (weight >= 1e-9)
    h = np.add.reduceat(((v * v).sum(axis=1) - np.repeat(size * size / 4, n)) * off, s) / np.maximum(2 * weight, 1e-9)
    ok &= np.abs(h) <= LARGEST
    center = np.round(d / 2 + side * np.where(ok, h, 0)[:, None], 2)
    r = np.hypot(center[:, 0], center[:, 1])
    ok &= (r >= .1) & (np.abs(np.hypot(*(d - center).T) - r) <= .02)
    o = q - np.repeat(center, n, axis=0)
    mid, turn = np.zeros_like(o), np.zeros(len(o))
    mid[1:] = (o[1:] + o[:-1]) / 2
    mid[s] = o[s]
    far = np.maximum(np.abs(np.hypot(o[:, 0], o[:, 1]) - np.repeat(r, n)), np.abs(np.hypot(mid[:, 0], mid[:, 1]) - np.repeat(r, n)))
    ok &= np.maximum.reduceat(far, s) <= CLOSE
    turn[1:] = np.arctan2(_cross(o[:-1], o[1:]), (o[:-1] * o[1:]).sum(axis=1))
    turn[s] = turn[s + 1]                                   # each piece begins with a step from the one before it, which does not count
    ok &= (np.minimum.reduceat(turn, s) > 0) | (np.maximum.reduceat(turn, s) < 0)                       # else it goes back on itself
    turn[s] = 0
    angle = np.add.reduceat(turn, s)
    return ok & (np.abs(angle) < SWEEP), np.column_stack((center, angle))
