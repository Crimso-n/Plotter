"""Pens, and how much of each loaded pen makes a colour."""
import re
from dataclasses import dataclass
from typing import NamedTuple

import numpy as np


class PenType(NamedTuple):
    name: str
    width: float
    strength: float


PEN_TYPES = {
    "fine": PenType("Fineliner", .4, .95),
    "ball": PenType("Ballpoint", .5, .75),
    "marker": PenType("Marker", 1, .85),
    "pencil": PenType("Pencil", .35, .4),
    "cpencil": PenType("Coloured pencil", .5, .55),
    "crayon": PenType("Crayon", 1.2, .65),
}
WIDTH, STRENGTH = (.1, 3), (.05, 1)

# Per rack slot: hatch angle, where its spiral sits inside a cell, and the order the pens draw in (light pens first).
ANGLE = (15, 75, 0, 45)
OFFSET = ((-.14, -.14), (.14, -.1), (0, .14), (.1, .12))
DRAW_ORDER = (2, 1, 0, 3)


@dataclass
class Pen:
    id: str
    name: str
    type: str
    color: str
    width: float
    strength: float

    def rgb(self):
        return np.array([int(self.color[i:i + 2], 16) for i in (1, 3, 5)]) / 255

    def alpha(self):
        """How solid its line looks on the screen."""
        return .8 if self.type == "marker" else self.strength * .95

    @classmethod
    def read(cls, d):
        """A pen from saved data; raises ValueError if it cannot be used."""
        try:
            p = cls(d["id"], d["name"], d["type"], d["color"], float(d["width"]), float(d["strength"]))
        except (KeyError, TypeError) as e:
            raise ValueError("not a pen") from e
        if not (isinstance(p.id, str) and isinstance(p.name, str) and p.type in PEN_TYPES and isinstance(p.color, str)
                and re.fullmatch("#[0-9a-fA-F]{6}", p.color) and WIDTH[0] <= p.width <= WIDTH[1] and STRENGTH[0] <= p.strength <= STRENGTH[1]):
            raise ValueError("not a pen")
        return p


def default_library():
    return [Pen(i, n, "fine", c, .4, .95) for i, n, c in
            (("c", "Cyan", "#12a8c9"), ("m", "Magenta", "#d6338a"), ("y", "Yellow", "#f2c318"), ("k", "Black", "#26262b"))]


def brightness(rgb):
    """0 to 1 from red, green and blue in 0 to 255."""
    rgb = np.asarray(rgb, float)
    return (.3 * rgb[..., 0] + .59 * rgb[..., 1] + .11 * rgb[..., 2]) / 255


class Rack:
    """The four pens in the rack and which of them are in use."""

    def __init__(self, pens, on=(True,) * 4):
        self.pens = list(pens)
        self.on = [bool(o) for o in on]

    def active(self):
        return [i for i in DRAW_ORDER if self.on[i]]

    def one(self, wanted):
        """The pen to draw with when only one is used."""
        return wanted if self.on[wanted] else self.active()[0]

    def darkest(self):
        use = [i for i in range(4) if self.on[i]]
        return max(use, key=lambda i: self.pens[i].strength * (3 - self.pens[i].rgb().sum()))

    def mix(self, rgb):
        """How much of each pen (0 to 1) makes these colours: (n, 3) in 0 to 255 -> (n, 4).

        Ink takes light away, so densities (-log) add up. The darkest pen fully laid down counts as black, and a small
        price on ink makes one dark pen win over a stack of coloured ones.
        """
        ink = np.array([-np.log(np.maximum(.02, 1 - p.strength * (1 - p.rgb()))) if on else np.zeros(3) for p, on in zip(self.pens, self.on)])
        want = np.minimum(ink.sum(axis=1).max() / 3, -np.log(np.maximum(.02, np.asarray(rgb, float) / 255)))
        size, seq = (ink ** 2).sum(axis=1), sorted(range(4), key=lambda k: -ink[k].sum())
        a = np.zeros((len(want), 4))
        for _ in range(40):
            for k in seq:
                if size[k] > 0:
                    rest = want - sum(a[:, j, None] * ink[j] for j in range(4) if j != k)
                    a[:, k] = np.clip((rest @ ink[k] - .03) / size[k], 0, 1)
        return a

    def mix_cells(self, rgb):
        """mix() for the cells of a picture, in the order they are drawn: colours that nearly match share the ink of the first one seen."""
        rgb = np.asarray(rgb).astype(int)
        key = (rgb[:, 0] >> 3) << 10 | (rgb[:, 1] >> 3) << 5 | rgb[:, 2] >> 3
        _, first, back = np.unique(key, return_index=True, return_inverse=True)
        return self.mix(rgb[first])[back.ravel()]
