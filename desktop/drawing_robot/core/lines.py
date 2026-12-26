"""Lines in millimetres: packed storage, ordering, joining, smoothing and thinning out points."""
from bisect import bisect_left, bisect_right

import numpy as np


class Lines:
    """Many polylines in one array: points (n, 2), and starts (m + 1) where each line begins (the last entry is the end)."""

    __slots__ = ("points", "starts")

    def __init__(self, points, starts):
        self.points = points
        self.starts = starts

    @classmethod
    def of(cls, lines):
        if not len(lines):
            return cls(np.zeros((0, 2)), np.zeros(1, int))
        return cls(np.concatenate(lines), np.concatenate(([0], np.cumsum([len(l) for l in lines]))))

    def __len__(self):
        return len(self.starts) - 1

    def __getitem__(self, i):
        i = range(len(self))[i]
        return self.points[self.starts[i]:self.starts[i + 1]]

    def __iter__(self):
        s = self.starts.tolist()
        return (self.points[a:b] for a, b in zip(s, s[1:]))

    def __add__(self, other):
        if not len(other):
            return self
        if not len(self):
            return other
        return Lines(np.concatenate((self.points, other.points)), np.concatenate((self.starts, other.starts[1:] + self.starts[-1])))

    def steps(self):
        """Length of the step to each point from the one before it; 0 at the start of a line."""
        d = np.zeros(len(self.points))
        if len(d) > 1:
            d[1:] = np.hypot(*np.diff(self.points[:, :2], axis=0).T)
            d[self.starts[:-1]] = 0
        return d

    def lengths(self):
        c = np.concatenate(([0], np.cumsum(self.steps())))
        return c[self.starts[1:]] - c[self.starts[:-1]]

    def length(self):
        return float(self.steps().sum())

    def pick(self, index, flip=None):
        """The lines with these numbers, in this order; those marked in flip run the other way."""
        index = np.asarray(index, int)
        n = (self.starts[1:] - self.starts[:-1])[index]
        starts = np.concatenate(([0], np.cumsum(n)))
        k = np.arange(starts[-1]) - np.repeat(starts[:-1], n)
        first, last = self.starts[index], self.starts[index + 1] - 1
        at = np.repeat(first, n) + k
        if flip is not None:
            at = np.where(np.repeat(flip, n), np.repeat(last, n) - k, at)
        return Lines(self.points[at], starts)

    def shift(self, dx, dy):
        return Lines(self.points + (dx, dy), self.starts)


EMPTY = Lines.of([])


def crop(lines, w, h):
    """Leave out what lies outside a sheet of w by h. A line that crosses the edge ends there, and may come back as another."""
    p = lines.points
    outside = ((p < -.02) | (p > (w + .02, h + .02))).any(axis=1)
    if outside.any():
        hit, out = np.add.reduceat(outside, lines.starts[:-1]) > 0, []
        for l, cut in zip(lines, hit.tolist()):
            if cut:
                out += _crop(l, w, h)
            else:
                out.append(l)
        lines = Lines.of(out)
    return Lines(np.clip(lines.points, 0, (w, h)), lines.starts)


def _crop(line, w, h):
    out, piece = [], []
    for (ax, ay), (bx, by) in zip(line.tolist(), line[1:].tolist()):
        s, e = 0.0, 1.0                                     # the part of this step that is inside
        for d, low, high in ((bx - ax, -ax, w - ax), (by - ay, -ay, h - ay)):
            if d:
                u, v = sorted((low / d, high / d))
                s, e = max(s, u), min(e, v)
            elif low > 0 or high < 0:
                s = 2.0
        if s < e:
            if s > 0 or not piece:
                piece = [(ax + (bx - ax) * s, ay + (by - ay) * s)]
                out.append(piece)
            piece.append((ax + (bx - ax) * e, ay + (by - ay) * e))
        if s >= e or e < 1:
            piece = []
    return [np.array(q) for q in out]


def order(lines, start=(0, 0), check=None):
    """Sort lines so the pen always goes to the nearest free end next, turning lines round where that end is the last point."""
    n = len(lines)
    if n == 0:
        return lines
    pts, s = lines.points, lines.starts
    ends = np.empty((2 * n, 2))                      # start 0, end 0, start 1, end 1 ...
    ends[0::2], ends[1::2] = pts[s[:-1]], pts[s[1:] - 1]
    by_x = np.argsort(ends[:, 0], kind="stable")
    x, y = ends[by_x, 0], ends[by_x, 1].copy()
    where = np.empty(2 * n, int)
    where[by_x] = np.arange(2 * n)
    ids, xs, left = by_x, x.tolist(), 2 * n
    cx, cy = float(start[0]), float(start[1])
    out, flip, w = [], [], 5.0
    for step in range(n):
        if check and step % 2000 == 0:
            check()
        while True:                                  # look in a strip around the pen, as wide as the last hop suggests
            a, b = bisect_left(xs, cx - w), bisect_right(xs, cx + w)
            if b > a:
                d = np.hypot(x[a:b] - cx, y[a:b] - cy)
                k = int(d.argmin())
                best = float(d[k])
                if best <= w:
                    break
                w = best if best < 1e8 else w * 4
            else:
                w *= 4
        same = np.flatnonzero(d == best)
        e = int(ids[a + same].min()) if len(same) > 1 else int(ids[a + k])
        i, r = e >> 1, e & 1
        out.append(i)
        flip.append(r)
        y[where[2 * i]] = y[where[2 * i + 1]] = 1e9  # used
        far = ends[e ^ 1]
        cx, cy = float(far[0]), float(far[1])
        w = max(best * 1.5, 1.0)
        if (step + 1) * 4 > left and left > 64:      # drop the used ends now and then
            keep = y < 1e8
            ids, x, y = ids[keep], x[keep], y[keep]
            where = np.full(2 * n, -1)
            where[ids] = np.arange(len(ids))
            xs, left = x.tolist(), left + 2 * (step + 1)
    return lines.pick(out, np.array(flip, bool))


def simplify(p, e):
    """Leave out points that lie within e of the straight line between the ones kept (Douglas-Peucker)."""
    n = len(p)
    if n < 3:
        return p
    keep = np.zeros(n, bool)
    keep[0] = keep[-1] = True
    x, y = p[:, 0], p[:, 1]
    xl, yl = x.tolist(), y.tolist()
    todo = [(0, n - 1)]
    while todo:
        a, b = todo.pop()
        if b - a < 2:
            continue
        ax, ay = xl[a], yl[a]
        bx, by = xl[b] - ax, yl[b] - ay
        size = (bx * bx + by * by) ** .5
        if b - a < 24:                               # short stretches are quicker without numpy
            far, at = 0.0, -1
            for i in range(a + 1, b):
                dx, dy = xl[i] - ax, yl[i] - ay
                d = (dx * dx + dy * dy) ** .5 if size < 1e-9 else abs(dx * by - dy * bx) / size
                if d > far:
                    far, at = d, i
        else:
            dx, dy = x[a + 1:b] - ax, y[a + 1:b] - ay
            d = np.hypot(dx, dy) if size < 1e-9 else np.abs(dx * by - dy * bx) / size
            at = int(d.argmax())
            far, at = float(d[at]), at + a + 1
        if far > e:
            keep[at] = True
            todo.append((a, at))
            todo.append((at, b))
    return p[keep]


def closed(p):
    return len(p) > 2 and abs(p[0, 0] - p[-1, 0]) + abs(p[0, 1] - p[-1, 1]) < 1e-6


def smooth(p, win=2, tol=.12):
    """Average each point with win neighbours on both sides, then simplify. Closed lines stay closed, open ones keep their ends."""
    n = len(p)
    if n < 3:
        return p
    ring = closed(p)
    q = p[:-1] if ring else p
    m = len(q)
    if m < 3:
        return p
    if ring:
        ext = np.concatenate((q[-win:], q, q[:win])) if m >= win else q[np.arange(-win, m + win) % m]
        o = sum(ext[k:k + m] for k in range(2 * win + 1)) / (2 * win + 1)
        h = m >> 1
        return np.concatenate((simplify(o[:h + 1], tol), simplify(np.concatenate((o[h:], o[:1])), tol)[1:]))
    ext, cnt = np.zeros((m + 2 * win, 2)), np.zeros((m + 2 * win, 1))
    ext[win:-win], cnt[win:-win] = q, 1
    o = sum(ext[k:k + m] for k in range(2 * win + 1)) / sum(cnt[k:k + m] for k in range(2 * win + 1))
    o[0], o[-1] = q[0], q[-1]
    return simplify(o, tol)


def sharp(p, cell):
    """Smooth a line of pixels but keep its corners: each stretch between two sharp turns is smoothed on its own, and the
    corner is put back where the two straight arms meet."""
    n, reach, limit = len(p), 4, np.radians(55)
    ring = n > 4 and closed(p)
    q = p[:-1] if ring else p
    m = len(q)
    if m < 2 * reach + 3:
        return smooth(p, 2, cell * .3)
    i = np.arange(m) if ring else np.arange(reach, m - reach)
    u, v = q[i] - q[(i - reach) % m], q[(i + reach) % m] - q[i]
    size = np.hypot(u[:, 0], u[:, 1]) * np.hypot(v[:, 0], v[:, 1])
    with np.errstate(invalid="ignore", divide="ignore"):
        turn = np.where(size > 0, np.arccos(np.clip((u * v).sum(axis=1) / size, -1, 1)), 0)
    corners = []
    if turn.max() >= limit:
        turn = np.round(turn, 9)
        for j in np.flatnonzero(turn >= limit).tolist():
            around = [j + d for d in range(-reach, reach + 1) if d]
            around = [k % len(turn) for k in around] if ring else [k if 0 <= k < len(turn) else None for k in around]
            if all(k is None or turn[k] < turn[j] or (turn[k] == turn[j] and s >= reach) for s, k in enumerate(around)):
                corners.append(int(i[j]))
    if not corners:
        return smooth(p, 2, cell * .3)
    if ring:                                          # start the ring at its first corner
        r = corners[0]
        q = np.concatenate((q[r:], q[:r], q[r:r + 1]))
        cut = [c - r for c in corners] + [m]
    else:
        cut = [0] + corners + ([m - 1] if corners[-1] != m - 1 else [])
    parts = [q[a:b + 1] for a, b in zip(cut, cut[1:])]
    k = len(parts)
    meet = [_corner(parts[j], parts[(j + 1) % k], parts[(j + 1) % k][0], cell) if ring or j + 1 < k else None for j in range(k)]
    out = []
    for j, part in enumerate(parts):
        begins, ends = ring or j > 0, ring or j < k - 1
        for cutoff in (4, 2, 1):
            t = part[cutoff if begins else 0:len(part) - (cutoff if ends else 0)]
            if len(t) >= 2:
                break
        else:
            t = part[:0]
        if not out:
            out.append((meet[-1] if begins else part[0])[None])
        out.append(smooth(t, 2, cell * .3) if len(t) > 2 else t)
        out.append((meet[j] if ends else part[-1])[None])
    return simplify(np.concatenate(out), cell * .12)


def _corner(a, b, at, cell):
    """Where the straight ends of two stretches meet; `at` itself if they are too short or meet far away."""
    la, lb = len(a), len(b)
    if la < 9 or lb < 9:
        return at
    a1, a0, b1, b0 = a[max(1, la - 7)], a[max(0, la - 17)], b[min(lb - 2, 6)], b[min(lb - 1, 16)]
    u, v = a1 - a0, b1 - b0
    den = u[0] * v[1] - u[1] * v[0]
    if abs(den) < 1e-9:
        return at
    x = a0 + u * (((b0[0] - a0[0]) * v[1] - (b0[1] - a0[1]) * v[0]) / den)
    return x if np.hypot(*(x - at)) < 3 * cell else at


def edge_smooth(p, cw, ch):
    """A line along the edges of cells -> a smooth line in mm. Taking the middle of each edge turns steps into slopes."""
    mid = (p[:-1] + p[1:]) / 2 * (cw, ch)
    if len(p) > 2 and (p[0] == p[-1]).all():
        mid = np.concatenate((mid, mid[:1]))
    else:
        mid = np.concatenate((p[:1] * (cw, ch), mid, p[-1:] * (cw, ch)))
    return smooth(mid, 2, min(cw, ch) * .08)


def join(a, b):
    """Short pieces, each from corner a[i] to corner b[i] (any numbers), joined into chains.

    A chain is a list of ends: 2 * piece for its a end, 2 * piece + 1 for its b end.
    """
    a, b = np.asarray(a).tolist(), np.asarray(b).tolist()
    at = {}
    for i, (p, q) in enumerate(zip(a, b)):
        at.setdefault(p, []).append(i)
        at.setdefault(q, []).append(i)
    used = bytearray(len(a))

    def extend(line, v):
        while True:
            for s in at[v]:
                if not used[s]:
                    break
            else:
                return
            used[s] = 1
            if a[s] == v:
                line.append(2 * s + 1)
                v = b[s]
            else:
                line.append(2 * s)
                v = a[s]

    out = []
    for i in range(len(a)):
        if not used[i]:
            used[i] = 1
            line = [2 * i, 2 * i + 1]
            extend(line, b[i])
            line.reverse()
            extend(line, a[i])
            out.append(line)
    return out


def walk(px, nx):
    """Follow one pixel wide lines. px: pixel numbers (row * nx + column), none on the border of the grid.

    Goes as straight as it can through crossings. Returns lists of positions in px, those of closed lines ending where they began.
    """
    m = len(px)
    if not m:
        return []
    where = np.full(int(px.max()) + nx + 2, -1, np.int32)
    where[px] = np.arange(m)
    nb = where[px[:, None] + np.array([-nx - 1, -nx, -nx + 1, -1, 1, nx - 1, nx, nx + 1])]
    has = nb >= 0
    count = has.sum(axis=1)
    near, first = nb[has].tolist(), np.concatenate(([0], np.cumsum(count))).tolist()
    x, y = (px % nx).tolist(), (px // nx).tolist()
    used, out = bytearray(m), []

    def follow(s):
        used[s] = 1
        line, cur, prev = [s], s, -1
        while True:
            free = [j for j in near[first[cur]:first[cur + 1]] if not used[j]]
            if not free:
                break
            nxt = free[0]
            if prev >= 0 and len(free) > 1:
                dx, dy, best = x[cur] - x[prev], y[cur] - y[prev], -9
                for j in free:
                    go = (x[j] - x[cur]) * dx + (y[j] - y[cur]) * dy
                    if go > best:
                        best, nxt = go, j
            used[nxt] = 1
            line.append(nxt)
            prev, cur = cur, nxt
        if len(line) > 2 and cur in near[first[s]:first[s + 1]]:
            line.append(s)
        return line

    for i in np.flatnonzero(count == 1).tolist():
        if not used[i]:
            out.append(follow(i))
    for i in range(m):
        if not used[i]:
            out.append(follow(i))
    return out


def pixel_lines(px, nx, cw, ch, shortest, check=None):
    """One pixel wide lines -> smooth lines in mm, without those shorter than `shortest`."""
    out = []
    for n, w in enumerate(walk(px, nx)):
        if check and n % 200 == 0:
            check()
        if len(w) >= 3:
            q = px[w]
            s = sharp(np.stack(((q % nx + .5) * cw, (q // nx + .5) * ch), axis=1), cw)
            if np.hypot(*np.diff(s, axis=0).T).sum() >= shortest:
                out.append(s)
    return out
