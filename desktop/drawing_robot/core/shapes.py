"""Shapes with repeats: circles, squares, polygons and lines, each copied with a small change from one copy to the next."""
from dataclasses import dataclass, replace

import numpy as np

from .lines import EMPTY, Lines, order
from .parts import passes, thick

KINDS = ("line", "circle", "square", "polygon")
SIDES, COPIES, WIDTH, TURN = (3, 12), (1, 40), (.45, 3), (0, 360)
DASH, DOT = 6, .15                          # where pens are mixed: pen widths from one dash to the next, and mm the pen moves at least
FEWEST, MOST = 3, 96                        # % of a pen under which it is left out, and over which its line has no gaps


@dataclass(frozen=True)
class Shape:
    kind: str = "square"
    x: float = 0                            # its middle, mm on the upright sheet
    y: float = 0
    size: float = 60
    turn: float = 0                         # degrees
    width: float = .8
    sides: int = 6
    colour: tuple = (0, 0, 0, 100)          # how much of each pen, %
    copies: int = 1
    dx: float = 0                           # what changes from one copy to the next
    dy: float = 0
    dturn: float = 0
    dsize: float = 0
    dwidth: float = 0
    dcolour: tuple = (0, 0, 0, 0)

    @classmethod
    def read(cls, d, pens=4):
        """A shape from saved data; raises ValueError if it cannot be used."""
        try:
            numbers = {k: float(d[k]) for k in ("x", "y", "size", "turn", "width", "dx", "dy", "dturn", "dsize", "dwidth")}
            colours = {k: tuple(float(v) for v in d[k]) for k in ("colour", "dcolour")}
            s = cls(kind=d["kind"], sides=int(d["sides"]), copies=int(d["copies"]), **numbers, **colours)
        except (KeyError, TypeError, ValueError, OverflowError) as e:
            raise ValueError("not a shape") from e
        if not (s.kind in KINDS and SIDES[0] <= s.sides <= SIDES[1] and COPIES[0] <= s.copies <= COPIES[1] and len(s.colour) == len(s.dcolour) == pens
                and np.isfinite([*numbers.values(), *s.colour, *s.dcolour]).all() and max(map(abs, numbers.values())) < 1e4):
            raise ValueError("not a shape")
        return s

    def copy(self, i):
        """The copy with this number; 0 is the shape itself."""
        return replace(self, x=self.x + self.dx * i, y=self.y + self.dy * i, size=max(1, self.size + self.dsize * i), turn=self.turn + self.dturn * i,
                       width=max(WIDTH[0], self.width + self.dwidth * i),
                       colour=tuple(min(100, max(0, c + d * i)) for c, d in zip(self.colour, self.dcolour)))

    def reach(self):
        """How far it goes from its middle."""
        return self.size * (.5 ** .5 if self.kind == "square" else .5)

    def refit(self, old, new):
        """The same shape on another sheet, where it takes as much room as on the old one."""
        k = min(new.w, new.h) / min(old.w, old.h)
        return replace(self, x=self.x * new.w / old.w, y=self.y * new.h / old.h, size=self.size * k, dx=self.dx * k, dy=self.dy * k, dsize=self.dsize * k)

    def away(self, x, y):
        """How far a place is from its line."""
        p = self.points()
        d, v = np.diff(p, axis=0), (x, y) - p[:-1]
        t = np.clip((v * d).sum(axis=1) / np.maximum((d * d).sum(axis=1), 1e-9), 0, 1)
        return max(0, np.hypot(*(v - t[:, None] * d).T).min() - self.width / 2)

    def points(self, out=0):
        """Its line, or one that runs beside it, `out` mm further out."""
        a, r = np.radians(self.turn), self.size / 2
        if self.kind == "line":
            along, across = np.array((np.cos(a), np.sin(a))), np.array((-np.sin(a), np.cos(a)))
            return np.array((self.x, self.y)) + np.stack((-r * along, r * along)) + out * across
        if self.kind == "circle":
            r = max(.2, r + out)
            n, first = max(20, int(np.ceil(2 * np.pi * r / 1.2))), a
        else:
            n, first = (4, a + np.pi / 4) if self.kind == "square" else (self.sides, a - np.pi / 2)
            r = max(.2, (r * 2 ** .5 if self.kind == "square" else r) + out / np.cos(np.pi / n))
        t = first + np.arange(n + 1) % n * 2 * np.pi / n
        return np.stack((self.x + r * np.cos(t), self.y + r * np.sin(t)), axis=1)


def starter(sheet, pen=0):
    """What there is to see before anything is drawn."""
    short = min(sheet.w, sheet.h)
    return Shape("square", sheet.w / 2, sheet.h / 2, round(short * .2), colour=only(pen), copies=12, dturn=5, dsize=round(short * .05))


def fresh(kind, sheet, pen=3):
    """A new shape in the middle of the sheet. There is one of it; copies would be turned and larger."""
    short = min(sheet.w, sheet.h)
    return Shape(kind, sheet.w / 2, sheet.h / 2, round(short * (.4 if kind == "line" else .24)), colour=only(pen), dturn=5, dsize=round(short * .05))


def only(pen):
    return tuple(100 * (p == pen) for p in range(4))


def hit(shapes, x, y, near):
    """The number of the shape at this place: the one whose line is nearest and not further than `near`, or else the smallest one
    around it. -1: there is none."""
    line, around, smallest = -1, -1, np.inf
    for n, shape in enumerate(shapes):
        for i in range(shape.copies):
            s = shape.copy(i)
            far = np.hypot(x - s.x, y - s.y)
            if far <= s.reach() + s.width / 2 + near:
                if (away := s.away(x, y)) <= near:
                    near, line = away, n
                if s.kind != "line" and far < s.size / 2 and s.size <= smallest:
                    smallest, around = s.size, n
    return line if line >= 0 else around


def shares(colour, rack):
    """How much of each pen that is on makes a colour, %. If none of its pens is, the nearest one takes their place."""
    use = [c if on else 0 for c, on in zip(colour, rack.on)]
    return only(rack.one(int(np.argmax(colour)))) if max(use) < FEWEST <= max(colour) else use


def trace_shapes(shapes, rack, check=lambda: None):
    """Lines for each of the four pens, in mm on the upright sheet."""
    out = [[] for _ in range(4)]
    for shape in shapes:
        for i in range(shape.copies):
            check()
            s = shape.copy(i)
            for p, c in enumerate(shares(s.colour, rack)):
                pen = rack.pens[p].width
                if c > MOST:
                    by = passes(s.width, pen)                   # in one go, however wide: round and round, or there and back
                    out[p].append(np.concatenate([s.points(d)[::-1 if k % 2 else 1] for k, d in enumerate(by)]))
                elif c >= FEWEST:
                    out[p] += thick(Lines.of(dashes(s.points(), c / 100, pen, p / 4)), s.width, pen)
    return [order(Lines.of(l), check=check) if l else EMPTY for l in out]


def dashes(line, share, pen, late):
    """Dashes that cover this share of a line. A pen makes each one longer by its own width, so nothing is shorter than a dot.

    late: how much of the way from one dash to the next the first one is late, so that the pens do not all begin at the same place.
    """
    far = np.concatenate(([0], np.cumsum(np.hypot(*np.diff(line, axis=0).T))))
    period = max(DASH * pen, (DOT + pen) / share)               # little of a colour: dots, further apart
    on = share * period - pen
    a = np.arange(-late * period, far[-1], period)
    a, b = np.maximum(a, 0), np.minimum(a + on, far[-1])
    a, b = a[b - a >= .1], b[b - a >= .1]
    ends = [np.stack([np.interp(v, far, line[:, k]) for k in (0, 1)], axis=1) for v in (a, b)]
    i, j = np.searchsorted(far, a, "right"), np.searchsorted(far, b, "left")        # the corners between its ends stay in a dash
    return [np.concatenate((ends[0][k:k + 1], line[i[k]:j[k]], ends[1][k:k + 1])) for k in range(len(a))]
