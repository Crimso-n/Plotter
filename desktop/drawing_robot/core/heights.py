"""Grids of heights: lines of equal height, and smoothing. For models, maps and Contour with one pen."""
import numpy as np

from .lines import EMPTY, Lines, join

# which sides of a cell (0 top, 1 right, 2 bottom, 3 left) a line crosses, by which corners are higher (8 4 2 1 = clockwise from top left)
_CROSS = np.array([[[-1, -1], [-1, -1]], [[3, 2], [-1, -1]], [[2, 1], [-1, -1]], [[3, 1], [-1, -1]], [[0, 1], [-1, -1]], [[0, 3], [2, 1]],
                   [[0, 2], [-1, -1]], [[0, 3], [-1, -1]], [[0, 3], [-1, -1]], [[0, 2], [-1, -1]], [[0, 1], [3, 2]], [[0, 1], [-1, -1]],
                   [[3, 1], [-1, -1]], [[2, 1], [-1, -1]], [[3, 2], [-1, -1]], [[-1, -1], [-1, -1]]])


def level_lines(v, level, sx, sy, inside=None):
    """The lines along which the heights v, on a grid with steps of sx and sy, pass through a level.

    inside: cells with a corner that is not inside are left out.
    """
    above, nx = v > level, v.shape[1]
    kind = above[:-1, :-1] * 8 + above[:-1, 1:] * 4 + above[1:, 1:] * 2 + above[1:, :-1]
    use = (kind > 0) & (kind < 15)
    if inside is not None:
        use &= inside[:-1, :-1] & inside[:-1, 1:] & inside[1:, 1:] & inside[1:, :-1]
    j, i = np.nonzero(use)
    side = _CROSS[kind[j, i]]
    cell, piece = np.nonzero(side[..., 0] >= 0)
    if not len(cell):
        return EMPTY
    j, i, side = j[cell, None], i[cell, None], side[cell, piece]
    down = (side == 1) | (side == 3)                            # on a grid line that runs down, or on one that runs across
    j, i = j + (side == 2), i + (side == 1)
    a, b = v[j, i], v[j + down, i + ~down]
    f = (level - a) / (b - a)
    ends = np.stack(((i + f * ~down) * sx, (j + f * down) * sy), axis=-1).reshape(-1, 2)
    edge = (j * nx + i) * 2 + down
    return Lines.of([ends[c] for c in join(edge[:, 0], edge[:, 1])])


def soften(h, times=1):
    """The mean with the cells around, taken over again a few times. Below 0 there is nothing: that stays so and does not count."""
    there = h >= 0
    n = np.maximum(_nine(there.astype(float)), 1)
    for _ in range(times):
        h = np.where(there, _nine(np.where(there, h, 0)) / n, -1)
    return h


def _nine(v):
    p = np.pad(v, 1)
    p = p[:-2] + p[1:-1] + p[2:]
    return p[:, :-2] + p[:, 1:-1] + p[:, 2:]
