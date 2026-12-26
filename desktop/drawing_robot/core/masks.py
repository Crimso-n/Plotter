"""Working with black and white grids: groups of touching pixels, thinning to centre lines."""
import numpy as np


def around(nx):
    return np.array([-nx - 1, -nx, -nx + 1, -1, 1, nx - 1, nx, nx + 1])


class Blobs:
    """Groups of touching pixels in a mask, numbered in the order their first pixel comes, row by row."""

    def __init__(self, mask, diagonal=True):
        ny, self.nx = mask.shape
        w, d = self.nx + 1, int(diagonal)
        f = np.zeros(ny * w + 1, np.int8)
        f[1:].reshape(ny, w)[:, :-1] = mask != 0
        step = np.diff(f, append=np.int8(0))
        a, b = np.flatnonzero(step == 1), np.flatnonzero(step == -1)        # runs of pixels: [a, b) with one empty column per row
        lo, hi = np.searchsorted(b, a + w - d, "right"), np.searchsorted(a, b + w + d, "left")
        n = np.maximum(hi - lo, 0)
        src = np.repeat(np.arange(len(a)), n)
        dst = np.repeat(lo - np.concatenate(([0], np.cumsum(n)[:-1])) if len(n) else lo, n) + np.arange(n.sum())
        root = np.arange(len(a))
        while len(src):                                                       # touching runs end up with the same root
            p, q = root[src], root[dst]
            differ = p != q
            src, dst, p, q = src[differ], dst[differ], p[differ], q[differ]
            np.minimum.at(root, np.maximum(p, q), np.minimum(p, q))
            while True:
                up = root[root]
                if (up == root).all():
                    break
                root = up
        first, self.of_run = np.unique(root, return_inverse=True)
        self.of_run = self.of_run.ravel()
        self.count = len(first)
        self.a, self.b, self.w = a, b, w
        self.size = np.bincount(self.of_run, b - a, self.count).astype(int)

    def boxes(self):
        """x0, y0, x1, y1 of every group, the last two included."""
        y, x0, x1 = self.a // self.w, self.a % self.w, (self.b - 1) % self.w
        out = np.empty((4, self.count), int)
        out[:2], out[2:] = 1 << 30, -1
        np.minimum.at(out[0], self.of_run, x0)
        np.minimum.at(out[1], self.of_run, y)
        np.maximum.at(out[2], self.of_run, x1)
        np.maximum.at(out[3], self.of_run, y)
        return out

    def pixels(self, wanted):
        """Pixel numbers (row * nx + column) of the wanted groups (bool per group) and the group of each, sorted by group, then number."""
        r = np.flatnonzero(wanted[self.of_run])
        r = r[np.argsort(self.of_run[r], kind="stable")]
        n = self.b[r] - self.a[r]
        at = np.repeat(self.a[r] - self.a[r] // self.w, n) + np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n)
        return at, np.repeat(self.of_run[r], n)

    def totals(self, weight):
        """Sum of a grid over each group."""
        c = np.concatenate(([0], np.cumsum(weight.ravel(), dtype=float)))
        a, b = self.a - self.a // self.w, self.b - self.b // self.w
        return np.bincount(self.of_run, c[b] - c[a], self.count)


def spread(mask, diagonal=True):
    """Every pixel that is set or touches one that is."""
    m = np.zeros((mask.shape[0] + 2, mask.shape[1] + 2), bool)
    m[1:-1, 1:-1] = mask
    if diagonal:
        r = m[:, :-2] | m[:, 1:-1] | m[:, 2:]
        return r[:-2] | r[1:-1] | r[2:]
    return m[:-2, 1:-1] | m[2:, 1:-1] | m[1:-1, :-2] | m[1:-1, 2:] | m[1:-1, 1:-1]


def thin(px, nx, size, check=None):
    """Thin strokes to one pixel wide centre lines (Guo-Hall). px: pixel numbers, none on the border; returns those left, rising."""
    b = np.zeros(size, bool)
    b[px] = True
    near, mark = around(nx), np.zeros(size, np.int32)
    todo = px[~b[px[:, None] + near].all(axis=1)] if len(px) else px          # only the rim can go; the inside follows later
    queue, turn, idle = [[todo], [todo]], 0, 0
    while idle < 2:
        if check:
            check()
        c = np.concatenate(queue[turn])
        queue[turn] = []
        c = c[b[c]]
        mark[c] = np.arange(len(c))
        c = c[mark[c] == np.arange(len(c))]                                   # each pixel once
        p9, p2, p3, p8, p4, p7, p6, p5 = b[c[:, None] + near].T
        turns = (~p2 & (p3 | p4)).astype(np.int8) + (~p4 & (p5 | p6)) + (~p6 & (p7 | p8)) + (~p8 & (p9 | p2))
        n1 = (p9 | p2).astype(np.int8) + (p3 | p4) + (p5 | p6) + (p7 | p8)
        n2 = (p2 | p3).astype(np.int8) + (p4 | p5) + (p6 | p7) + (p8 | p9)
        n = np.minimum(n1, n2)
        stay = (p6 | p7 | ~p9) & p8 if turn == 0 else (p2 | p3 | ~p5) & p4
        go = c[(turns == 1) & (n >= 2) & (n <= 3) & ~stay]
        if len(go):
            b[go] = False
            t = (go[:, None] + near).ravel()
            t = t[b[t]]
            queue[0].append(t)
            queue[1].append(t)
            idle = 0
        else:
            idle += 1
        turn ^= 1
        if not queue[turn]:
            queue[turn] = [px[:0]]
    return px[b[px]]
