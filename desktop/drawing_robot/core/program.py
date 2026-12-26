"""From lines to G-code for the plotter (Marlin), with the time and place of every move.

Machine coordinates: X 0 is the left edge of the paper, Y 0 the edge at the Y switch, normally the front. The pen rack is at
negative X. Near it the pen lift hits the standing pens, so there Y changes only along the slot of the pen being swapped.
"""
from bisect import bisect_right

import numpy as np

from . import arcs as arc
from .lines import crop
from .motion import SERVO, TOP_SPEED, seconds
from .pens import DRAW_ORDER
from .sheet import BED_X, BED_Y

UP, DOWN, RACK = 0, 1, 2
AHEAD = 16                      # moves that the plotter plans ahead of the pen


class Program:
    """lines: the G-code. at: seconds from the start until each line is done.

    The pen goes from xy[i - 1] to xy[i], leaving at go[i] and arriving at t[i]. kind[i]: UP, DOWN or RACK (swapping pens);
    slot[i]: whose pen it holds, -1 for none; line[i]: the G-code line that does it. lift, lower: the lines that move the pen.
    """

    def __init__(self, lines, at, xy, kind, slot, go, t, line, lift, lower):
        self.lines, self.at, self.xy, self.kind, self.slot, self.go, self.t, self.line = lines, at, xy, kind, slot, go, t, line
        self.lift, self.lower = lift, lower
        self.seconds = float(at[-1])
        d = np.concatenate(([0], np.hypot(*np.diff(xy, axis=0).T)))
        self.drawn = [float(d[(kind == DOWN) & (slot == q)].sum()) for q in range(4)]
        self.travel = float(d[kind != DOWN].sum())
        self.strokes = int(((kind[1:] == DOWN) & (kind[:-1] != DOWN)).sum())
        self.changes = len({int(q) for q in slot[kind == DOWN]})
        self._ends = self._down = None
        stop = np.array([l.startswith(("M400", "G4 ", "G28", "M84")) for l in lines])
        self._over = np.maximum.accumulate(np.where(stop, at, 0))
        moves = np.flatnonzero([l[:3] in ("G0 ", "G1 ", "G2 ", "G3 ") for l in lines])
        before = np.searchsorted(moves, np.arange(len(lines)), side="right") - 1 - AHEAD
        if len(moves):
            self._over = np.maximum(self._over, np.where(before >= 0, at[moves[np.maximum(before, 0)]], 0))

    def text(self):
        return "\n".join(self.lines) + "\n"

    def position(self, seconds):
        """(x, y, slot, kind, i, f): the pen is a part f of the way along move i."""
        i = min(int(np.searchsorted(self.t, seconds)), len(self.t) - 1)
        if i == 0 or seconds <= self.go[i]:                 # waiting for the pen lift
            i = max(i, 1)
            return *self.xy[i - 1].tolist(), int(self.slot[i]), int(self.kind[i]), i, 0.0
        f = min(1.0, (seconds - self.go[i]) / max(self.t[i] - self.go[i], 1e-9))
        x, y = (self.xy[i - 1] + (self.xy[i] - self.xy[i - 1]) * f).tolist()
        return x, y, int(self.slot[i]), int(self.kind[i]), i, f

    def time_of_line(self, n):
        """Seconds until line n is done; -1: before the first."""
        return float(self.at[min(n, len(self.at) - 1)]) if n >= 0 else 0.0

    def line_at(self, seconds):
        """The line that is carried out at this time."""
        return min(int(np.searchsorted(self.at, seconds, "right")), len(self.at) - 1)

    def between(self, n):
        """The pen's time when the plotter has just taken line n: (at least, at most). Every stop before line n is over then, and all
        but the last few moves; and it never starts a line that it has not taken."""
        n = min(n, len(self.at) - 1)
        return (float(self._over[n - 1]) if n > 0 else 0.0), (float(self.at[n]) if n >= 0 else 0.0)

    def is_down(self, n):
        """Whether the pen is on the paper after line n."""
        if self._down is None:
            now, self._down = False, []
            for l in self.lines:
                now = l == self.lower[0] or (now and l != self.lift[0])
                self._down.append(now)
        return n >= 0 and self._down[n]

    def line_of_byte(self, size):
        """How many lines are complete in the first `size` bytes of the file."""
        if self._ends is None:
            self._ends = np.cumsum([len(l) + 1 for l in self.lines]).tolist()
        return bisect_right(self._ends, size)


def make_program(job, s, arcs=True, check=lambda: None):
    """job: Lines for each pen slot in mm on the upright sheet; s: Settings."""
    sheet, place = s.sheet(), s.place()
    job = [crop(q, sheet.w, sheet.h) for q in job]
    lane, slide = place.lane_x, s.slide
    xy, kind, slot = [np.array([[BED_X[0], BED_Y[0]]], float)], [np.zeros(1, np.int8)], [np.full(1, -1)]
    marks = {}                                              # comments, by the number of the move they come before

    def add(points, kinds, slots):
        xy.append(np.asarray(points, float))
        kind.append(np.broadcast_to(np.asarray(kinds, np.int8), len(points)))
        slot.append(np.broadcast_to(np.asarray(slots), len(points)))

    y, holding = 0.0, -1
    if any(len(q) for q in job):
        add([[lane, 0]], UP, -1)
    for q in [q for q in DRAW_ORDER if len(job[q])] + [-1]:
        if holding >= 0:                                    # into the slot at the open end of its L, along it, and pull off the pen
            a = place.slot_y(holding) + slide
            add([[lane, y], [lane, a]], UP, holding)
            marks[sum(map(len, xy))] = f"; put the pen back in slot {holding + 1}"
            add([[place.slot_x, a], [place.slot_x, a - slide], [lane, a - slide]], RACK, [holding, holding, -1])
            y = a - slide
        if q < 0:
            break
        a = place.slot_y(q)
        add([[lane, y], [lane, a]], UP, -1)
        marks[sum(map(len, xy))] = f"; take the pen from slot {q + 1}"
        add([[place.slot_x, a], [place.slot_x, a + slide], [lane, a + slide]], RACK, [-1, q, q])
        p = sheet.to_bed(job[q].points)
        if s.y_switch == "front":                           # Y 0 is the front edge, the bottom of the picture
            p[:, 1] = sheet.bed_h - p[:, 1]
        down = np.full(len(p), DOWN)
        down[job[q].starts[:-1]] = UP
        add(p, down, q)
        y, holding = p[-1, 1], q
    if holding >= 0:
        add([[lane, y], [lane, 0]], UP, -1)
    add([[0, 0]], UP, -1)
    check()

    xy = np.round(np.concatenate(xy), 2) + 0.0
    kind, slot = np.concatenate(kind), np.concatenate(slot)
    moves = np.concatenate(([True], (np.diff(xy, axis=0) != 0).any(axis=1)))
    number = np.cumsum(moves) - 1
    marks = {int(number[i - 1]) + 1: m for i, m in marks.items()}
    xy, kind, slot = xy[moves], kind[moves], slot[moves]
    down = kind == DOWN
    change = np.concatenate(([False], down[1:] != down[:-1]))
    speed = {UP: min(s.travel_speed, TOP_SPEED), DOWN: min(s.draw_speed, TOP_SPEED), RACK: min(s.swap_speed, TOP_SPEED)}

    # the moves to send: the number of the last point of each, its centre from its first point, and its angle (0: straight)
    n = len(xy)
    last, center, angle = np.arange(1, n), np.zeros((n - 1, 2)), np.zeros(n - 1)
    if arcs and down.any():
        edge = np.flatnonzero(np.diff(np.concatenate(([False], down, [False]))))                        # pen down from move edge[0] up to edge[1], ...
        last, center, angle = arc.fit(xy, edge[::2] - 1, edge[1::2] - 1, check)
        up = np.flatnonzero(~down)[1:]
        last = np.concatenate((last, up))
        k = np.argsort(last)
        last, center, angle = last[k], np.concatenate((center, np.zeros((len(up), 2))))[k], np.concatenate((angle, np.zeros(len(up))))[k]
    check()

    first = np.concatenate(([0], last[:-1]))
    d = xy[last] - xy[first]
    size = np.maximum(np.hypot(d[:, 0], d[:, 1]), 1e-9)
    begin = d / size[:, None]
    end, v = begin.copy(), np.array([speed[UP], speed[DOWN], speed[RACK]], float)[kind[last]]
    k = np.flatnonzero(angle)
    c, o, r = center[k], d[k] - center[k], np.hypot(*center[k].T)                                       # o: from the centre to its end
    side = (np.sign(angle[k]) / r)[:, None]
    begin[k], end[k] = np.stack((c[:, 1], -c[:, 0]), axis=1) * side, np.stack((-o[:, 1], o[:, 0]), axis=1) * side
    size[k], v[k] = r * np.abs(angle[k]), np.minimum(v[k], np.sqrt(s.acceleration * r))
    moving = np.concatenate(([0], np.cumsum(seconds(size, v, s.acceleration, begin, end, change[last]))))
    path = np.concatenate(([0], np.cumsum(np.hypot(*np.diff(xy, axis=0).T))))
    moving = np.interp(path, path[np.concatenate(([0], last))], moving)
    pause = SERVO + s.servo_wait / 1000                     # for one move of the pen lift
    waited = np.cumsum(change) * pause + pause
    t = moving + waited
    go = np.concatenate(([0], moving[:-1])) + waited

    # the text
    # M280: Marlin moves the servo as soon as it reads it, even while earlier moves run, so M400 comes first. S-1 switches the servo
    # off after the wait, so it does not shake while the motors run; its gears hold the pen.
    wait = round(s.servo_wait)
    lift, lower = ([f"M280 P0 S{round(a)}", *([f"G4 P{wait}"] if wait else []), "M280 P0 S-1"] for a in (s.pen_up, s.pen_down))
    out, point, extra = [], [], []

    def put(text, i, more=0.0):
        out.append(text)
        point.append(i)
        extra.append(more)

    def pen(move, i, more=0.0):
        for text, done in zip(("M400", *move), (0, SERVO, pause, pause)):
            put(text, i, done + more)

    way = f"portrait, turned {'clockwise' if s.turn == 'cw' else 'counter-clockwise'}" if s.portrait else "landscape"
    for text in (f"; Drawing Robot: {s.paper} {way}", "G21", "G90", f"M204 S{round(s.acceleration)}"):
        put(text, 0, -pause)
    pen(lift, 0, -pause)
    for text in ("G28 Y", "G28 X"):                         # Y first: X could run through the pens in the rack
        put(text, 0)
    x, y = xy[:, 0].tolist(), xy[:, 1].tolist()
    kinds, changes, feed = kind.tolist(), change.tolist(), {k: f" F{round(f * 60)}" for k, f in speed.items()}
    f, line, before = None, np.zeros(n, int), 0
    for i, (cx, cy), w in zip(last.tolist(), center.tolist(), angle.tolist()):
        k = kinds[i]
        if before + 1 in marks:
            put(marks[before + 1], before)
        if changes[before + 1]:
            pen(lower if k == DOWN else lift, before)
        line[before + 1:i + 1] = len(out)
        if w:
            text = f"G{3 if w > 0 else 2} X{x[i]} Y{y[i]} I{cx} J{cy}"
        else:
            text = f"G{1 if k else 0} X{x[i]} Y{y[i]}"
        put(text if feed[k] == f else text + feed[k], i)
        f, before = feed[k], i
    for text in ("M400", "M84", "; done"):
        put(text, before)
    at = t[np.array(point)] + np.array(extra)
    return Program(out, at, xy, kind, slot, go, t, line, lift, lower)
