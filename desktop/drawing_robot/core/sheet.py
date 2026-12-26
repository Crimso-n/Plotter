"""The paper and where it and the pen rack are on the machine."""
from dataclasses import dataclass

import numpy as np

PAPERS = {"A3": (420, 297), "A4": (297, 210), "A5": (210, 148), "A6": (148, 105)}
BED_X, BED_Y = (-29, 427), (-6, 303)      # how far the machine can go, as in the firmware
BED_MID_Y = 148.5                         # the rack is centred on an A3 sheet


@dataclass(frozen=True)
class Sheet:
    """A sheet as you look at the picture (w by h), and how it lies on the bed: portrait paper is turned onto its side."""
    size: str = "A3"
    portrait: bool = False
    turn: str = "cw"

    @property
    def bed_w(self):
        return PAPERS[self.size][0]

    @property
    def bed_h(self):
        return PAPERS[self.size][1]

    @property
    def w(self):
        return self.bed_h if self.portrait else self.bed_w

    @property
    def h(self):
        return self.bed_w if self.portrait else self.bed_h

    def to_bed(self, p):
        """Points on the upright picture (Y down) -> on the paper as it lies on the bed (Y down)."""
        p = np.asarray(p, float)
        if not self.portrait:
            return p
        x, y = p[..., 0], p[..., 1]
        return np.stack((self.h - y, x) if self.turn == "cw" else (y, self.w - x), axis=-1)

    def from_bed(self, p):
        p = np.asarray(p, float)
        if not self.portrait:
            return p
        x, y = p[..., 0], p[..., 1]
        return np.stack((y, self.h - x) if self.turn == "cw" else (self.w - y, x), axis=-1)


@dataclass(frozen=True)
class RackPlace:
    """Where the rack is, in machine coordinates. dock: gap between the paper and the parked clamp; pitch: between two slots."""
    dock: float = 12
    pitch: float = 45

    @property
    def dock_x(self):
        return -self.dock

    @property
    def slot_x(self):
        return -(self.dock + 11)

    @property
    def lane_x(self):
        """Near the rack the pen lift would hit the standing pens, so Y only changes here or along the slot of the pen."""
        return 20 - self.dock

    def slot_y(self, i):
        return BED_MID_Y + (i - 1.5) * self.pitch
