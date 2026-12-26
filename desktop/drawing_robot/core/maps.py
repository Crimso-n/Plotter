"""Maps: lines of equal height around a route from a watch or an app, seen from above or at an angle."""
import io
import re
import zipfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from xml.etree import ElementTree

import numpy as np

from .heights import level_lines, soften
from .ink import rounded
from .lines import EMPTY, Lines, order
from .parts import close_to, fewer, finer, seen_part, thick

STEP, LIFT, TILT, WIDTH, GAP = (1, 100), (2, 40), (10, 80), (.45, 2.5), (0, 3)
STEPS = (1, 2, 5, 10, 20, 25, 50, 100)      # heights between lines to choose from by itself, m
RING, DOT = 2.6, 1.5                        # how large the start and the end of the route are, mm from the middle
LARGEST = 60_000_000
SCALE = (0, 300)                            # what black and white of a picture stand for, m


class MapError(Exception):
    """Says in plain words why a file cannot be used."""


@dataclass(eq=False)
class Map:
    name: str
    route: np.ndarray                       # (n, 3): x, y and height in m; x and y in m from the middle, or in % of the sheet with hills
    hills: object = None                    # the height at x, y in % of the sheet (samples only)
    picture: object = None                  # a picture that is bright where the ground is high
    step: float = 0                         # the height between lines that suits it, m; 0: worked out from the ground

    def climbs(self):
        """Whether the file says how high the route goes."""
        return len(self.route) > 1 and np.abs(self.route[:, 2] - self.route[0, 2]).max() > .5

    @property
    def flat(self):
        """Whether there is nothing to draw but the route."""
        return not (self.hills or self.picture or self.climbs())

    def words(self):
        """Where the ground comes from."""
        if self.picture:
            return "The hills come from your picture: bright is high. " + (
                "They go from the lowest to the highest point of the route." if self.climbs() else f"They go from {SCALE[0]} to {SCALE[1]} m.")
        if self.hills:
            return "An example, with made-up hills."
        if self.climbs():
            return "The hills are worked out from the heights along your route."
        return "This file has no heights, so only the route is drawn."


@dataclass(frozen=True)
class Terrain:
    """How a map is drawn."""
    tilted: bool = False                    # seen at an angle instead of from above
    step: float = 0                         # height between two lines, m; 0: what suits the ground
    lift: float = 18                        # from the lowest to the highest place when tilted, mm
    tilt: float = 45                        # degrees
    width: float = .8                       # of the route, mm
    gap: float = 1                          # left free on both sides of the route, mm
    pen: int = 3
    fifth_pen: int = 3                      # for every fifth line
    route_pen: int = 1


# ---------- files

def open_route(path):
    path = Path(path)
    name = path.name
    try:
        with open(path, "rb") as f:
            data = f.read(LARGEST)
    except FileNotFoundError:
        raise MapError(f"Can’t find {name}. It may have been moved or deleted.") from None
    except OSError:
        raise MapError(f"Can’t read {name}. Check that no other program has it open and that you may open it.") from None
    if data[8:12] == b".FIT":
        raise MapError(f"{name} is a FIT file. Export the route as GPX or TCX instead and open that.")
    try:
        if data.startswith(b"PK"):                              # KMZ: a KML file in a ZIP file
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                with z.open(next(n for n in z.namelist() if n.lower().endswith(".kml"))) as f:
                    data = f.read(LARGEST)
        points = _points(ElementTree.fromstring(data))
    except (ElementTree.ParseError, zipfile.BadZipFile, StopIteration, ValueError, LookupError, RuntimeError, NotImplementedError):
        raise MapError(f"{name} isn’t a route this program can open. Use GPX, KML or TCX.") from None
    p = np.array(points, float).reshape(-1, 3)
    p = p[np.isfinite(p).all(axis=1) & (np.abs(p[:, :2]) <= (360, 90)).all(axis=1)]
    if len(p) < 2:
        raise MapError(f"There’s no route in {name}.")
    return Map(name, on_ground(p))


def on_ground(p):
    """Longitudes, latitudes and heights -> metres from the middle, Y toward the south."""
    p = p[::max(1, int(np.ceil(len(p) / 3000)))]
    lon, lat = p[:, 0].mean(), p[:, 1].mean()
    return np.stack(((p[:, 0] - lon) * 111320 * np.cos(np.radians(lat)), (lat - p[:, 1]) * 110540, p[:, 2]), axis=1)


def _points(root):
    """The points of the first kind of route found in a GPX, KML or TCX file: (longitude, latitude, height)."""
    def named(el, name):
        return [e for e in el.iter() if isinstance(e.tag, str) and e.tag.rsplit("}", 1)[-1] == name]

    def number(el, name):
        try:
            return float(named(el, name)[0].text)
        except (IndexError, TypeError, ValueError):
            return None

    def numbers(text):
        v = [float(n) for n in text if n]
        return (v[0], v[1], v[2] if len(v) > 2 else 0)

    for tag in ("trkpt", "rtept"):                              # GPX
        found = named(root, tag)
        if found:
            return [(float(e.get("lon")), float(e.get("lat")), number(e, "ele") or 0) for e in found if e.get("lon") and e.get("lat")]
    found = [(number(e, "LongitudeDegrees"), number(e, "LatitudeDegrees"), number(e, "AltitudeMeters") or 0) for e in named(root, "Trackpoint")]
    if found:                                                   # TCX, without the points where the watch had no signal
        return [p for p in found if None not in p]
    found = named(root, "coord")                                # KML: a track, lines, or only places
    if found:
        return [numbers((e.text or "").split()) for e in found if len((e.text or "").split()) > 1]
    lines = [c for l in named(root, "LineString") for c in named(l, "coordinates")] or named(root, "coordinates")
    return [numbers(q.split(",")) for e in lines for q in re.sub(r"\s*,\s*", ",", e.text or "").split() if "," in q]


# ---------- samples

def _hills(parts, low, slope):
    def height(x, y):
        return low + slope * (100 - y) + sum(h * np.exp(-((x - a) ** 2 + (y - b) ** 2) / (2 * r * r)) for a, b, h, r in parts)
    return height


@lru_cache(maxsize=1)
def maps():
    """The samples."""
    run = _hills([(28, 68, 120, 20), (72, 30, 95, 24), (55, 55, 40, 30), (85, 80, 70, 16)], 20, .4)
    t = np.arange(141) / 140 * 2 * np.pi
    x, y = 50 + 30 * np.cos(t) + 7 * np.cos(3 * t), 52 + 24 * np.sin(t) + 6 * np.sin(2 * t)
    out = [Map("Run", np.stack((x, y, run(x, y)), axis=1), run)]
    climb = _hills([(68, 36, 260, 20), (68, 36, 80, 8), (30, 66, 55, 9), (46, 52, 70, 9), (14, 80, 12, 5), (84, 78, 38, 9), (20, 30, 30, 10),
                    (40, 20, 34, 8), (88, 22, 26, 7), (52, 84, 28, 8), (78, 56, 36, 8), (10, 50, 24, 7), (60, 92, 22, 6), (34, 38, 22, 6),
                    (90, 52, 18, 6), (24, 92, 20, 6)], 10, .15)
    w = np.array([(12, 82), (20, 75), (30, 66), (38, 59), (46, 52), (54, 46), (60, 42), (64, 39), (68, 36)], float)
    for _ in range(4):                                          # cut the corners off, so that the path gets round
        w = np.concatenate((w[:1], np.stack((.75 * w[:-1] + .25 * w[1:], .25 * w[:-1] + .75 * w[1:]), axis=1).reshape(-1, 2), w[-1:]))
    t = np.arange(len(w)) / (len(w) - 1)
    p = _sideways(w, np.where(t > .45, 1.4 * np.sin(t * 46) * (1 - t) * 1.8, 0))        # zigzags near the top
    return out + [Map("Mountain", np.column_stack((p, climb(p[:, 0], p[:, 1]))), climb, step=10)]


def _sideways(p, by):
    d = p[np.minimum(np.arange(len(p)) + 1, len(p) - 1)] - p[np.maximum(np.arange(len(p)) - 1, 0)]
    return p + np.stack((-d[:, 1], d[:, 0]), axis=1) * (by / np.hypot(*d.T))[:, None]


# ---------- on the sheet

class Ground:
    """A map laid on a sheet: the heights on a grid of n by n over the square around the sheet, and the route in mm on that square."""

    def __init__(self, map, sheet, check=lambda: None):
        self.side = side = max(sheet.w, sheet.h)
        self.n = n = int(np.clip(rounded(side / 1.4), 120, 300))
        self.cell, self.corner = side / (n - 1), np.array(((side - sheet.w) / 2, (side - sheet.h) / 2))
        size, axis = np.array((sheet.w, sheet.h)), np.arange(n) * self.cell
        if map.hills:
            place = map.route[:, :2] / 100 * size
            self.heights = map.hills((axis - self.corner[0]) / sheet.w * 100, (axis[:, None] - self.corner[1]) / sheet.h * 100)
        else:
            place = map.route[:, :2]
            if len(place):                                      # with half as much again of country around it
                low, high = place.min(axis=0), place.max(axis=0)
                place = size / 2 + (place - (low + high) / 2) * (size / (np.maximum(high - low, 20) * 1.5)).min()
        self.route = np.column_stack((place + self.corner, map.route[:, 2]))
        self.back, self.front = 0, n - 1                        # the rows between which there is ground
        if map.picture:
            self.back, self.front = (int(np.clip(rounded(v / self.cell), 0, n - 1)) for v in (self.corner[1], self.corner[1] + sheet.h))
            nx, ny = (max(2, int(rounded(v / self.cell))) for v in size)
            rgb = map.picture.sampler(sheet.w, sheet.h, contrast=0)(nx, ny).astype(float)
            i, j = (np.clip(rounded((axis - c) / v * (k - 1)), 0, k - 1).astype(int) for c, v, k in zip(self.corner, size, (nx, ny)))
            low, high = (map.route[:, 2].min(), map.route[:, 2].max()) if map.climbs() else SCALE
            self.heights = low + soften(rgb.sum(axis=2)[j][:, i] / 765, 2) * (high - low)      # softened: single pixels are no hills
        elif not map.hills:
            self.heights = _spread(self.route, axis, .3 * size.min(), check) if map.climbs() else np.zeros((n, n))
        self.low, self.high = float(self.heights.min()), float(self.heights.max())
        wanted = (self.high - self.low) / 12                    # about twelve lines
        self.step = map.step or (min(STEPS, key=lambda s: abs(s - wanted)) if self.high - self.low >= 1 else 10)

    def path(self):
        """The route as a smooth line with points .4 mm or more apart, or None."""
        p = self.route[:, :2]
        if len(p) < 2:
            return None
        wide = np.concatenate((p[:1], p[:1], p, p[-1:], p[-1:]))
        p = sum(wide[k:k + len(p)] for k in range(5)) / 5
        keep, (x, y) = [0], p[0]
        for i, (a, b) in enumerate(p.tolist()):
            if (a - x) ** 2 + (b - y) ** 2 >= .16:
                keep.append(i)
                x, y = a, b
        return p[keep if len(keep) > 1 else [0, -1]]

    def at(self, p):
        """The height at points of the square."""
        i, j = np.clip((p / self.cell).astype(int), 0, self.n - 2).T
        fx, fy = np.clip(p / self.cell - np.stack((i, j), axis=1), 0, 1).T
        h = self.heights
        return (h[j, i] * (1 - fx) + h[j, i + 1] * fx) * (1 - fy) + (h[j + 1, i] * (1 - fx) + h[j + 1, i + 1] * fx) * fy


def _spread(route, axis, far, check):
    """Heights for the country around a route: near it those of the route, further away more and more their mean."""
    p = route[::max(1, int(np.ceil(len(route) / 250)))]
    mean, always = p[:, 2].mean(), 1 / far ** 2
    across, out = (axis[:, None] - p[:, 0]) ** 2 + .5, np.empty((len(axis), len(axis)))
    for j, y in enumerate(axis):
        if j % 50 == 0:
            check()
        w = 1 / (across + (y - p[:, 1]) ** 2)
        out[j] = (w @ p[:, 2] + always * mean) / (w.sum(axis=1) + always)
    return out


# ---------- lines

def trace_map(map, how, sheet, rack, check=lambda: None, ground=None):
    """Lines for each of the four pens, in mm on the upright sheet."""
    ground = ground or Ground(map, sheet, check)
    pens = [rack.one(p) for p in (how.pen, how.fifth_pen, how.route_pen)]
    width = [rack.pens[p].width for p in pens]
    lines, fifth, path = EMPTY, EMPTY, ground.path()
    route = EMPTY if path is None else Lines.of([path])
    ends = [] if path is None else [path[:1], path[-1:]]
    view, step = Tilted(ground, how) if how.tilted and not map.flat else None, how.step or ground.step
    if not map.flat:
        for k in range(int(np.ceil(ground.low / step)), int(np.floor(ground.high / step)) + 1):
            check()
            l = level_lines(ground.heights, k * step, ground.cell, ground.cell)
            l = view.seen(l, k * step, .25)[0] if view else l
            if k % 5:
                lines = lines + l
            else:
                fifth = fifth + l
    if view:
        lines = lines + view.front()
        if ends:
            route, ends = view.seen(route, ground.at(path), .4)
    check()
    ends = [(Lines.of([np.concatenate((e, e + .01))]), r) for e, r in zip(ends, (RING, DOT)) if len(e)]     # a ring at the start, a dot at the end
    if how.gap > 0:
        for l, r in [(route, how.width / 2)] + ends:
            if len(l):
                lines, fifth = (_without(q, l, how.gap + r) for q in (lines, fifth))
    fifth = thick(fifth, 1.9 * width[1], width[1])              # twice as wide, so that they stand out
    route = thick(route, how.width, width[2]) + Lines.of([_disc(e.points[0], r, r == DOT, width[2]) for e, r in ends])
    jobs = [EMPTY] * 4
    for p, l in zip(pens, (lines, fifth, route)):
        jobs[p] = jobs[p] + order(fewer(l, .01).shift(*-ground.corner), jobs[p].points[-1] if len(jobs[p]) else (0, 0), check)
    return jobs


def _without(lines, clear, r):
    """Lines without what lies within r of others."""
    if not len(lines):
        return lines
    lines = finer(lines, .6)
    lines = seen_part(lines, ~close_to(clear, r, lines.points), 1)[0]
    ends = lines.points[lines.starts[1:] - 1] - lines.points[lines.starts[:-1]]
    ring = np.abs(ends).max(axis=1) < 1e-6 if len(lines) else []
    return lines.pick(np.flatnonzero(lines.lengths() >= np.where(ring, 2, 5)))         # no crumbs where a line runs along the edge of the gap


def _disc(middle, r, full, pen):
    """A circle, and if it is to be full, a spiral inside it."""
    turns = 1 + int(np.ceil((r - .15) / pen)) * full
    t = np.arange(turns * max(12, int(rounded(r * 6))) + 1) / max(12, int(rounded(r * 6)))
    r, a = r - (r - .15) * np.clip((t - 1) / max(1, turns - 1), 0, 1), t * 2 * np.pi
    return middle + np.stack((r * np.cos(a), r * np.sin(a)), axis=1)


class Tilted:
    """The ground seen at an angle: where its points are then, and which of them are behind a hill."""

    def __init__(self, ground, how):
        a = np.radians(how.tilt)
        self.ground, self.flat = ground, np.cos(a)
        self.lift = how.lift * np.sin(a)
        self.x = np.arange(int(ground.side / .5) + 1) * .5
        column = np.minimum(ground.n - 1, rounded(self.x / ground.cell)).astype(int)
        rows = self.up(np.arange(1, ground.front + 1)[:, None] * ground.cell, ground.heights[1:ground.front + 1, column])
        self.edge = rows[-1]
        self.horizon = np.concatenate((np.minimum.accumulate(rows[::-1])[::-1], np.full((1, len(self.x)), 1e9)))   # by row: of all in front

    def up(self, y, height):
        g = self.ground
        return g.side / 2 + (y - g.side / 2) * self.flat - ((height - g.low) / ((g.high - g.low) or 1) - .5) * self.lift

    def seen(self, lines, height, near):
        """What can be seen of lines at this height, and the first and the last point of the first one, as arrays without a point if hidden."""
        if not len(lines):
            return lines, []
        x, y = lines.points.T
        up = self.up(y, height)
        g, i = self.ground, np.clip(rounded(x / .5), 0, len(self.x) - 1).astype(int)
        row = y / g.cell
        there = (row > g.back - .01) & (row < g.front + .01)
        there &= up <= self.horizon[np.clip(rounded(row), 0, g.front).astype(int), i] + near
        p = np.stack((x, up), axis=1)
        return seen_part(Lines(p, lines.starts), there, 2)[0], [p[:1][there[:1]], p[-1:][there[-1:]]]

    def front(self):
        """The line along the front edge."""
        return Lines.of([np.stack((self.x, self.edge), axis=1)])
