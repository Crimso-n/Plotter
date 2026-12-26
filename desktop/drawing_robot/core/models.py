"""3D models drawn with lines: cut into slices, as a relief, or as a relief with rings of equal height (moiré)."""
import re
from dataclasses import dataclass
from functools import cached_property, lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

from .heights import level_lines, soften
from .ink import rounded
from .lines import EMPTY, Lines, join, order
from .parts import aside, fewer, finer, kept, seen_part

FILL = .84                                  # how much of the sheet a model takes
TOO_MANY = 3_000_000                        # triangles
LIGHT, COARSE = 40_000, 80                  # with more triangles than this it is turned as a copy made of this many cells
LAYERS, SPACING, LIFT = (4, 80), (1, 4), (2, 40)


class ModelError(Exception):
    """Says in plain words why a file cannot be used."""


@dataclass(eq=False)
class Model:
    name: str
    triangles: np.ndarray                   # (n, 3 corners, 3), within -1 to 1, Z up
    turn: tuple = (-55, 0, 0)               # degrees around X, Y and Z, around Z first: how it is shown at the beginning

    @cached_property
    def light(self):
        """Its triangles, or fewer if there are many: all corners in a cell of a coarse grid become one, in their middle."""
        t, n = self.triangles, COARSE + 1
        if len(t) <= LIGHT:
            return t
        cell = np.ravel_multi_index(rounded((t + 1) * (COARSE / 2)).astype(int).reshape(-1, 3).T, (n, n, n))
        count = np.maximum(np.bincount(cell, minlength=n ** 3), 1)
        middle = np.stack([np.bincount(cell, t[..., k].ravel(), n ** 3) / count for k in range(3)], axis=1)
        three = np.sort(cell.reshape(-1, 3), axis=1)
        three = three[(three[:, 0] < three[:, 1]) & (three[:, 1] < three[:, 2])]
        three = three[np.unique(three @ np.array([1 << 42, 1 << 21, 1]), return_index=True)[1]]
        return middle[three].astype(np.float32)


@dataclass(frozen=True)
class Solid:
    """How a model is drawn."""
    look: str = "slices"                    # slices, relief, moire
    layers: int = 24
    axis: int = 2                           # slices are cut across this one: 0 X, 1 Y, 2 Z
    see_through: bool = False
    back: int = -1                          # the pen for lines at the back; -1: the same one
    spacing: float = 1.8                    # mm between the lines of a relief
    lift: float = 24                        # mm from its lowest to its highest place
    pen: int = 3


# ---------- where a model comes from

def open_model(path):
    path = Path(path)
    name = path.name
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        raise ModelError(f"Can’t find {name}. It may have been moved or deleted.") from None
    except OSError:
        raise ModelError(f"Can’t read {name}. Check that no other program has it open and that you may open it.") from None
    t = _stl(data)
    if t is None:
        text = data.decode("utf8", "replace")
        t = _written_stl(text) if re.match(r"\s*solid", text) and "vertex" in text else _obj(text)
    if t is None:
        raise ModelError(f"{name} isn’t a model this program can open. Save it as STL or OBJ.")
    t = t[np.isfinite(t).all(axis=(1, 2))]
    if len(t) > TOO_MANY:
        raise ModelError(f"{name} has {len(t):,} triangles, too many for this program. Save it with fewer.")
    if not len(t) or np.ptp(t.reshape(-1, 3), axis=0).max() <= 0:
        raise ModelError(f"There’s no model in {name}.")
    low, high = t.min(axis=(0, 1)).astype(float), t.max(axis=(0, 1)).astype(float)
    return Model(name, ((t - (low + high) / 2) / ((high - low).max() / 2)).astype(np.float32))


def _stl(data):
    """The triangles of a binary STL file, or None if it isn't one."""
    n = int.from_bytes(data[80:84], "little") if len(data) >= 84 else 0
    if not n or 84 + n * 50 > len(data) or (data[:5].lower() == b"solid" and 84 + n * 50 != len(data)):
        return None
    kind = np.dtype([("normal", "<f4", 3), ("corners", "<f4", (3, 3)), ("more", "<u2")])
    return np.frombuffer(data, kind, n, 84)["corners"].copy()


def _written_stl(text):
    number = r"\s+([-+0-9.eE]+)"
    try:
        v = np.array(re.findall("vertex" + number * 3, text), np.float32)
    except ValueError:
        return None
    return v[:len(v) // 3 * 3].reshape(-1, 3, 3)


def _obj(text):
    corners, out = [], []
    try:
        for line in text.splitlines():
            if line.startswith("v "):
                corners.append([float(v) for v in line.split()[1:4]])
            elif line.startswith("f "):
                p = [int(q.split("/")[0]) for q in line.split()[1:]]
                p = [i - 1 if i > 0 else len(corners) + i for i in p]
                out += [(p[0], a, b) for a, b in zip(p[1:], p[2:])]
        if not out:
            return None
        return np.array(corners, np.float32)[np.array(out)]
    except (ValueError, IndexError):
        return None


def _surface(nu, nv, f):
    """A closed surface from points f(u, v), u and v from 0 to 1."""
    u, v = np.meshgrid(np.arange(nu + 1) / nu, np.arange(nv + 1) / nv, indexing="ij")
    p = np.stack(np.broadcast_arrays(*f(u, v * 2 * np.pi)), axis=-1)
    a, b, c, d = p[:-1, :-1], p[1:, :-1], p[1:, 1:], p[:-1, 1:]
    return np.stack((a, b, c, a, c, d), axis=2).reshape(-1, 3, 3).astype(np.float32)


@lru_cache(maxsize=1)
def models():
    """The samples."""
    sin, cos, pi = np.sin, np.cos, np.pi

    def vase(u, a):
        r = .25 + .28 * sin(pi * u ** .7) + .07 * sin(u * 14)
        return r * cos(a), r * sin(a), u * 2 - 1
    return [Model("Sphere", _surface(36, 48, lambda u, a: (sin(u * pi) * cos(a), sin(u * pi) * sin(a), cos(u * pi))), (-50, 0, 0)),
            Model("Torus", _surface(24, 48, lambda u, a: ((.7 + .3 * cos(u * 2 * pi)) * cos(a), (.7 + .3 * cos(u * 2 * pi)) * sin(a), .3 * sin(u * 2 * pi))), (-50, 0, 0)),
            Model("Vase", _surface(40, 40, vase), (-70, 0, 0))]


# ---------- how it looks from the front

class View:
    """A turned model seen from the front, on a grid of n by n cells over the square around the sheet."""

    def __init__(self, triangles, turn, sheet, n, check=lambda: None):
        (sa, sb, sc), (ca, cb, cc) = np.sin(np.radians(turn)), np.cos(np.radians(turn))
        self.matrix = np.array([[cb * cc, -cb * sc, sb], [ca * sc + sa * sb * cc, ca * cc - sa * sb * sc, -sa * cb],
                                [sa * sc - ca * sb * cc, sa * cc + ca * sb * sc, ca * cb]])
        self.n, side = n, max(sheet.w, sheet.h)
        self.cell = side / n                                    # mm
        p = triangles.reshape(-1, 3) @ self.matrix.T
        low, high = p[:, :2].min(axis=0), p[:, :2].max(axis=0)
        wide, tall = np.where(high > low, high - low, 1)
        self.scale = FILL * n / side * min(sheet.w / wide, sheet.h / tall)
        self.middle = (low + high) / 2
        check()
        x, y, z = (v.reshape(-1, 3) for v in self._cells(p).T)
        self.depth = _front(x, y, z, n, check)
        self.there = np.isfinite(self.depth)
        self.low, self.high = (self.depth[self.there].min(), self.depth[self.there].max()) if self.there.any() else (0, 0)

    def _cells(self, p):
        return np.stack(((p[:, 0] - self.middle[0]) * self.scale + self.n / 2, self.n / 2 - (p[:, 1] - self.middle[1]) * self.scale, p[:, 2]), axis=1)

    def place(self, p):
        """Points of the model -> where they are on the grid, in cells, and how near."""
        return self._cells(p @ self.matrix.T)

    def heights(self):
        """How near each cell is, from 0 to 1, a little smoothed; -1 where there is nothing."""
        return soften(np.where(self.there, (self.depth - self.low) / ((self.high - self.low) or 1), -1), 2)

    def shade(self):
        """How bright each cell is with a light at the top left, from 0 to 1."""
        z = np.pad(np.where(self.there, self.depth * self.scale, np.nan), 1, constant_values=np.nan)
        here, slope = z[1:-1, 1:-1], []
        for a, b in ((z[1:-1, :-2], z[1:-1, 2:]), (z[:-2, 1:-1], z[2:, 1:-1])):
            a, b = np.where(np.isnan(a), here, a), np.where(np.isnan(b), here, b)
            slope.append((b - a) / 2)
        return np.nan_to_num(np.clip((slope[0] * .45 + slope[1] * .6 + .66) / np.sqrt(slope[0] ** 2 + slope[1] ** 2 + 1), 0, 1))


def _front(x, y, z, n, check):
    """How near the nearest triangle is in the middle of each cell; -inf: there is none. x, y, z: (triangles, 3)."""
    out = np.full(n * n, -np.inf)
    area = (x[:, 1] - x[:, 0]) * (y[:, 2] - y[:, 0]) - (x[:, 2] - x[:, 0]) * (y[:, 1] - y[:, 0])
    x0, x1 = (np.clip(np.ceil(v), 0, n).astype(np.int32) for v in (x.min(axis=1) - .5001, x.max(axis=1) + .5001))
    y0, y1 = (np.clip(np.ceil(v), 0, n).astype(np.int32) for v in (y.min(axis=1) - .5001, y.max(axis=1) + .5001))
    use = np.flatnonzero((np.abs(area) >= 1e-9) & (x1 > x0) & (y1 > y0))
    wide, count = (x1 - x0)[use], ((x1 - x0) * (y1 - y0))[use].astype(int)
    x, y, z, area, x0, y0 = x[use], y[use], z[use], area[use], x0[use], y0[use]
    # as planes over the grid: how much of the first and the second corner, and the depth
    first = np.stack(((y[:, 1] - y[:, 2]), (x[:, 2] - x[:, 1]), x[:, 1] * y[:, 2] - x[:, 2] * y[:, 1])) / area
    second = np.stack(((y[:, 2] - y[:, 0]), (x[:, 0] - x[:, 2]), x[:, 2] * y[:, 0] - x[:, 0] * y[:, 2])) / area
    depth = first * (z[:, 0] - z[:, 2]) + second * (z[:, 1] - z[:, 2])
    depth[2] += z[:, 2]
    end, a = np.cumsum(count), 0
    while a < len(count):                                       # as many triangles at a time as have 300 000 cells between them
        check()
        b = max(a + 1, int(np.searchsorted(end, (end[a - 1] if a else 0) + 300_000)))
        t = np.repeat(np.arange(a, b), count[a:b])
        k = np.arange(len(t)) - np.repeat(end[a:b] - count[a:b] - (end[a - 1] if a else 0), count[a:b])
        px, py = x0[t] + k % wide[t], y0[t] + k // wide[t]
        qx, qy = px + .5, py + .5
        u, v = first[0, t] * qx + first[1, t] * qy + first[2, t], second[0, t] * qx + second[1, t] * qy + second[2, t]
        inside = (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6)
        t = t[inside]
        np.maximum.at(out, (py[inside] * n + px[inside]), depth[0, t] * qx[inside] + depth[1, t] * qy[inside] + depth[2, t])
        a = b
    return out.reshape(n, n)


def picture(model, turn, sheet, fine=2.0, light=False):
    """The shaded model on white paper, as an image of the sheet. fine: pixels per mm; light: quickly, with fewer triangles."""
    n = int(max(sheet.w, sheet.h) * fine)
    view = View(model.light if light else model.triangles, turn, sheet, n)
    grey = np.where(view.there, 60 + 172 * view.shade(), 255).astype(np.uint8)
    im, w, h = Image.fromarray(grey), sheet.w * fine, sheet.h * fine
    return im.crop([round(v) for v in ((n - w) / 2, (n - h) / 2, (n + w) / 2, (n + h) / 2)]).convert("RGB")


# ---------- lines

def trace_model(model, turn, how, sheet, rack, check=lambda: None):
    """Lines for each of the four pens, in mm on the upright sheet."""
    jobs, pen, side = [EMPTY] * 4, rack.one(how.pen), max(sheet.w, sheet.h)
    corner = (side - sheet.w) / -2, (side - sheet.h) / -2
    if how.look == "slices":
        view = View(model.triangles, turn, sheet, int(rounded(side / .42)), check)
        back = how.back if how.back >= 0 and rack.on[how.back] else pen
        front, behind = slices(model.triangles, view, how, back == pen, check)
        jobs[pen] = order(front.shift(*corner), (0, 0), check)
        jobs[back] = jobs[back] + order(behind.shift(*corner), (0, 0), check)
        return jobs
    n = min(520, int(rounded(side / .9)))
    h = soften(View(model.triangles, turn, sheet, n, check).heights(), 2)
    cell, lines = side / (n - 1), relief(h, sheet, how, check).shift(-corner[0], -corner[1])
    if how.look == "moire":
        rings = int(np.clip(rounded(26 / how.spacing), 6, 40))
        for k in range(1, rings + 1):
            check()
            lines += level_lines(h, k / (rings + 1), cell, cell, h >= 0)
    edge = level_lines(soften((h >= 0).astype(float), 2), .5, cell, cell)
    lines = lines + edge + aside(edge, rack.pens[pen].width * .8)       # its outline, twice as bold
    jobs[pen] = order(fewer(lines, .01).shift(*corner), (0, 0), check)
    return jobs


def slices(triangles, view, how, together, check):
    """Where evenly spaced planes cut the model: what can be seen, and what is behind something. together: not split up."""
    t = triangles.astype(float)
    along = t[:, :, how.axis]
    low, high = along.min(), along.max()
    loops = []
    for k in range(how.layers):
        check()
        d = along - (low + (k + .5) / how.layers * (high - low))
        up = d >= 0
        r, e = np.nonzero(up != np.roll(up, -1, axis=1))        # the two sides of each triangle that go through the plane
        f = (e + 1) % 3
        a, b = np.where(up[r, e], e, f), np.where(up[r, e], f, e)       # always downwards, so that two neighbours get the very same point
        p = t[r, a] + (t[r, b] - t[r, a]) * (d[r, a] / (d[r, a] - d[r, b]))[:, None]
        key = rounded(p * 1e4).astype(np.int64)
        key = (key[:, 0] * 100003 + key[:, 1]) * 100003 + key[:, 2]
        loops += [p[c] for c in join(key[0::2], key[1::2])]
    if not loops:
        return EMPTY, EMPTY
    lines = Lines.of(loops)
    lines = finer(Lines(view.place(lines.points), lines.starts), 1.2)
    x, y, z = lines.points.T
    i, j = (np.clip(np.floor(v), 0, view.n - 1).astype(int) for v in (x, y))
    seen = view.depth[j, i] <= z + (view.high - view.low) * .05
    lines = Lines(lines.points[:, :2] * view.cell, lines.starts)
    front, behind = (lines, EMPTY) if how.see_through and together else seen_part(lines, seen, 6)
    front, behind = (fewer(l, .01).pick(np.flatnonzero(l.lengths() >= 1)) for l in (front, behind))      # no dots where a line only touches the edge
    return front, behind if how.see_through else EMPTY


def relief(h, sheet, how, check):
    """Lines across the sheet that rise where the model is near; as a relief, the ones in front hide those behind them."""
    n, side = len(h), max(sheet.w, sheet.h)
    cell, left, top = side / (n - 1), (side - sheet.w) / 2, (side - sheet.h) / 2
    x = np.arange(int(sheet.w / .5) + 1) * .5
    across = (left + x) / cell
    near = np.clip(rounded(across), 0, n - 1).astype(int)
    horizon, lines, seen = np.full(len(x), 1e9), [], []
    for y in np.arange(sheet.h - 4, 4 - 1e-9, -how.spacing):
        check()
        down = float(np.clip((top + y) / cell, 0, n - 1))
        row, a, b = h[int(rounded(down))], h[int(down)], h[min(n - 1, int(down) + 1)]
        there = row >= 0
        if not there.any():
            continue
        row = np.where((a >= 0) & (b >= 0), a + (b - a) * (down % 1), row)              # between the cells too, or the line has steps
        height = np.interp(across, np.flatnonzero(there), row[there])
        ends = np.flatnonzero(np.diff(there[near], prepend=False, append=False))
        for a, b in zip(ends[::2], ends[1::2]):
            if b - a > 2:
                part = height[a:b]
                up = y - (part - np.linspace(part[0], part[-1], b - a)) * how.lift      # from one edge of the model to the other
                lines.append(np.stack((x[a:b], up), axis=1))
                seen.append(up < horizon[a:b] - .05 if how.look == "relief" else np.ones(b - a, bool))
                horizon[a:b] = np.minimum(horizon[a:b], up)
    return kept(Lines.of(lines), np.concatenate(seen)) if lines else EMPTY
