"""Working on stretches of lines: more points, fewer points, keeping only what is marked, moving aside, finding what is close."""
import numpy as np

from .lines import EMPTY, Lines


def finer(lines, step):
    """The same lines with more points, none further from the next than step."""
    p, first = lines.points, lines.starts[:-1]
    if not len(lines):
        return lines
    n = np.maximum(1, np.ceil(lines.steps() / step)).astype(int)    # how many points stand for each one: itself and those before it
    end = np.cumsum(n)
    k = np.arange(end[-1]) - np.repeat(end - n, n) + 1
    at = np.repeat(np.arange(len(p)), n)
    before = np.maximum(np.arange(len(p)) - 1, 0)
    before[first] = first
    a = p[before]
    return Lines(a[at] + (p - a)[at] * (k / n[at])[:, None], np.concatenate(([0], end[lines.starts[1:] - 1])))


def fewer(lines, tol):
    """The same lines without the points they do not need: those within tol of the straight line between their neighbours."""
    while len(lines.points) > 2:
        p, s = lines.points, lines.starts
        inner = (np.arange(len(p)) - np.repeat(s[:-1], np.diff(s))) % 2 == 1        # every other point: its neighbours stay
        inner[s[1:] - 1] = False
        i = np.flatnonzero(inner)
        v, d = p[i] - p[i - 1], p[i + 1] - p[i - 1]
        size = np.maximum(np.hypot(*d.T), 1e-9)
        along = (v * d).sum(axis=1) / size
        drop = i[(np.abs(v[:, 0] * d[:, 1] - v[:, 1] * d[:, 0]) <= tol * size) & (along >= 0) & (along <= size)]
        if not len(drop):
            break
        keep = np.ones(len(p), bool)
        keep[drop] = False
        lines = Lines(p[keep], np.concatenate(([0], np.cumsum(keep)))[s])
    return lines


def kept(lines, keep):
    """The parts of lines whose points are marked. A single point is no line."""
    if not keep.any():
        return EMPTY
    first = keep.copy()
    first[1:] &= ~keep[:-1]
    heads = lines.starts[:-1]
    first[heads] = keep[heads]
    run = np.cumsum(first)[keep] - 1
    n = np.bincount(run)
    return Lines(lines.points[keep][(n > 1)[run]], np.concatenate(([0], np.cumsum(n[n > 1]))))


def around(lines):
    """A function: at(d) gives for every point the number of the one d further on. It goes round in closed lines and stops at the ends
    of open ones."""
    n, ring = np.diff(lines.starts), _rings(lines)
    first, size = np.repeat(lines.starts[:-1], n), np.repeat(n, n) - ring       # a closed line ends with its first point again
    k = np.arange(len(first)) - first
    return lambda d: first + np.where(ring, (k + d) % size, np.clip(k + d, 0, size - 1))


def _rings(lines):
    """For every point whether its line is closed."""
    s, n = lines.starts, np.diff(lines.starts)
    return np.repeat((np.abs(lines.points[s[:-1]] - lines.points[s[1:] - 1]).max(axis=1) < 1e-6) & (n > 2), n)


def seen_part(lines, seen, near):
    """The part of lines whose points are marked as seen, and the hidden rest.

    Where a line runs along the edge of what hides it, the marks go to and fro. There each point goes with the `near` points on both
    sides of it. What is seen of a closed line stays in one piece, wherever that line begins.
    """
    at = around(lines)
    for _ in range(2):
        seen = sum(seen[at(d)] for d in range(-near, near + 1)) > near
    heads, n = lines.starts[:-1], np.arange(len(seen))
    hidden = np.minimum.reduceat(np.where(seen, len(seen), n), heads)       # the first hidden point of each line
    turn = at(np.repeat(np.where(hidden < lines.starts[1:], hidden - heads, 0), np.diff(lines.starts)) * _rings(lines))
    lines, seen = Lines(lines.points[turn], lines.starts), seen[turn]
    return kept(lines, seen), kept(lines, ~seen)


def aside(lines, by):
    """The same lines moved to one side."""
    p, s = lines.points, lines.starts
    if not len(p) or not by:
        return lines
    before, after = np.arange(len(p)) - 1, np.arange(len(p)) + 1
    before[s[:-1]], after[s[1:] - 1] = s[:-1], s[1:] - 1
    d = p[after] - p[before]
    size = np.hypot(*d.T)
    return Lines(p + np.stack((-d[:, 1], d[:, 0]), axis=1) * (by / np.where(size > 0, size, 1))[:, None], s)


def passes(width, pen):
    """Where a pen goes to make a line of this width: how far each pass is from its middle."""
    step = .95 * pen
    n = max(1, int(width / step + .5))
    return [(k - (n - 1) / 2) * step for k in range(n)]


def thick(lines, width, pen):
    """Lines as wide as this. Each is drawn in one go, there and back as often as the pen needs."""
    by, m = passes(width, pen), len(lines)
    if len(by) == 1 or not m:
        return lines
    out = Lines.of([l for d in by for l in aside(lines, d)])
    out = out.pick((np.arange(m)[:, None] + np.arange(len(by)) * m).ravel(), np.tile(np.arange(len(by)) % 2 == 1, m))
    return Lines(out.points, out.starts[::len(by)])


def close_to(lines, r, points):
    """Which points are within r of these lines (checked every r / 2 along them)."""
    a, b = lines.points[:-1], lines.points[1:]
    inside = np.ones(len(a), bool)
    inside[lines.starts[1:-1] - 1] = False                      # not from the end of one line to the start of the next
    a, b = a[inside], b[inside]
    n = np.maximum(1, np.ceil(np.hypot(*(b - a).T) / (r / 2))).astype(int)
    k = np.arange((n + 1).sum()) - np.repeat(np.cumsum(n + 1) - (n + 1), n + 1)
    on = np.repeat(a, n + 1, axis=0) + np.repeat(b - a, n + 1, axis=0) * (k / np.repeat(n, n + 1))[:, None]
    wide = 1 << 20

    def cell(p, dx=0, dy=0):
        q = np.floor(p / r).astype(np.int64) + (dx + 1000, dy + 1000)
        return q[:, 1] * wide + q[:, 0]

    key = cell(on)
    sort = np.argsort(key)
    key, on, near = key[sort], on[sort], np.zeros(len(points), bool)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            want = cell(points, dx, dy)
            lo, hi = np.searchsorted(key, want, "left"), np.searchsorted(key, want, "right")
            n = hi - lo
            who = np.repeat(np.arange(len(points)), n)
            j = np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n) + np.repeat(lo, n)
            near[who[np.hypot(*(on[j] - points[who]).T) < r]] = True
    return near
