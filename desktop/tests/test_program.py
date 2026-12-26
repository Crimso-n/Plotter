import math
import time

import numpy as np
import pytest
from conftest import fixture, lines
from replay import replay

from drawing_robot.core import arcs, motion, program
from drawing_robot.core.hand import Hand, write
from drawing_robot.core.lines import EMPTY, Lines, crop
from drawing_robot.core.picture import samples
from drawing_robot.core.program import make_program
from drawing_robot.core.settings import Settings
from drawing_robot.core.styles import DETAIL, Style, trace

G = fixture("gcode")


def recorded(e, **more):
    mk, mc = e["mk"], e["mc"]
    s = Settings(paper=e["sz"], portrait=e["port"], turn=e["turn"], pen_up=mk["up"], pen_down=mk["dn"], servo_wait=mk["wait"], slide=mk["side"],
                 swap_speed=mk["swap"], travel_speed=mk["trav"], teeth=mc["teeth"], microsteps=mc["micro"], draw_speed=mc["feed"], acceleration=mc["acc"], **more)
    return [Lines.of(lines(j)) for j in e["jobs"]], s


def job(*ls, pen=3):
    out = [EMPTY] * 4
    out[pen] = Lines.of([np.array(l, float) for l in ls])
    return out


@pytest.mark.parametrize("e", G, ids=[e["name"] for e in G])
def test_moves_equal_the_page(e, monkeypatch):
    monkeypatch.setattr(program, "crop", lambda q, w, h: q)               # the page draws past the edge of the paper
    j, s = recorded(e, y_switch="front")
    got, waits, _ = replay(make_program(j, s, arcs=False).lines)
    want, page_waits, _ = replay(e["out"].split("\n"))
    assert len(got) == len(want) and waits == pytest.approx(page_waits)
    a, b = np.array([g[:4] for g in got]), np.array([w[:4] for w in want])
    assert np.abs(a[:, :2] - b[:, :2]).max() < .0561 and np.array_equal(a[:, 2:], b[:, 2:])


@pytest.mark.parametrize("paper,portrait,turn", [("A3", False, "cw"), ("A3", True, "cw"), ("A3", True, "ccw"), ("A5", False, "cw"), ("A6", True, "ccw")])
def test_the_picture_is_not_mirrored(paper, portrait, turn):
    """Seen from above, with the front at the bottom, the drawing must look like the picture (whose Y runs down)."""
    s = Settings(paper=paper, portrait=portrait, turn=turn)
    j = job([[10, 5], [10, 60], [40, 60]])
    m = [p for p in replay(make_program(j, s).lines)[0] if p[3] == s.pen_down]
    a, b = np.array(m[0][:2]), np.array(m[1][:2])
    start = next(p for p in reversed(replay(make_program(j, s).lines)[0]) if p[3] == s.pen_up and p[4] < m[0][4])
    u, v = a - start[:2], b - a
    assert u[0] * v[1] - u[1] * v[0] > 0                                  # turns left on the picture, so left on the paper too
    sheet = s.sheet()
    if not portrait:
        assert start[:2] == (10, sheet.bed_h - 5)
    assert 0 <= start[0] <= sheet.bed_w and 0 <= start[1] <= sheet.bed_h  # in the front left corner of the bed


SETUPS = [dict(), dict(y_switch="back"), dict(paper="A5", portrait=True), dict(dock=18, spacing=60, slide=-30), dict(dock=5, spacing=25, slide=30),
          dict(paper="A6", portrait=True, turn="ccw", travel_speed=30, draw_speed=100)]


@pytest.mark.parametrize("setup", SETUPS)
@pytest.mark.parametrize("arc", [True, False])
def test_safe_moves(setup, arc):
    s = Settings(**setup)
    sheet, place, r = s.sheet(), s.place(), np.random.default_rng(3)
    t = np.linspace(0, 6.28, 50)[:, None]
    j = [Lines.of([r.random(2) * (sheet.w, sheet.h) + 20 * np.concatenate((np.cos(t), np.sin(t)), axis=1) for _ in range(8)]) for _ in range(4)]
    pen, x, y = s.pen_up, 0.0, 0.0
    for nx, ny, f, angle, n in replay(make_program(j, s, arcs=arc).lines)[0]:
        assert -29 <= nx <= 427 and -6 <= ny <= 303
        if min(x, nx) < place.lane_x - .01 and (x < -1 or nx < -1):       # beside the rack
            assert angle == s.pen_up
            if ny != y:
                assert x == nx == place.slot_x                            # along the L of a slot, by its length
                assert abs(ny - y) == pytest.approx(abs(s.slide)) and any(abs(min(y, ny) - min(place.slot_y(i), place.slot_y(i) + s.slide)) < .011 for i in range(4))
        if angle == s.pen_down:
            assert -.06 <= nx <= sheet.bed_w + .06 and -.06 <= ny <= sheet.bed_h + .06
        x, y, pen = nx, ny, angle
    assert (x, y) == (0, 0) and pen == s.pen_up


def marlin(d, v, a, start, end, stop):
    """Marlin's planner step by step: corner speeds, then a pass from the back and one from the front, then a trapezoid for each move."""
    n = len(d)
    e = [0.0] * (n + 1)
    for i in range(1, n):
        if stop[i]:
            continue
        c = -(end[i - 1][0] * start[i][0] + end[i - 1][1] * start[i][1])
        if c > .999999:
            e[i] = .05 ** 2
        else:
            c = max(c, -.999999)
            h = math.sqrt(.5 * (1 - c))
            e[i] = a * .08 * h / (1 - h)
            if d[i] < 1 and c < -.7071067812:
                e[i] = min(e[i], d[i] * a / max(math.acos(-c), .033))
        e[i] = min(e[i], v[i] ** 2, v[i - 1] ** 2)
    for i in range(n - 1, -1, -1):
        e[i] = min(e[i], e[i + 1] + 2 * a * d[i])
    for i in range(n):
        e[i + 1] = min(e[i + 1], e[i] + 2 * a * d[i])
    out = []
    for i in range(n):
        top = min(v[i] ** 2, (e[i] + e[i + 1]) / 2 + a * d[i])
        up, down = (top - e[i]) / (2 * a), (top - e[i + 1]) / (2 * a)
        out.append((math.sqrt(top) - math.sqrt(e[i])) / a + (math.sqrt(top) - math.sqrt(e[i + 1])) / a + max(0, d[i] - up - down) / math.sqrt(top))
    return out


def test_time_equals_marlins_planner():
    r = np.random.default_rng(5)
    for size in (.3, 3, 60):
        n = 400
        d, v = r.random(n) * size + .01, r.choice([15.0, 40, 120], n)
        turn = np.cumsum(np.where(r.random(n) < .8, r.normal(0, .2, n), r.random(n) * 6))
        u = np.stack((np.cos(turn), np.sin(turn)), axis=1)
        stop = r.random(n) < .1
        got = motion.seconds(d, v, 800, u, u, stop)
        assert np.allclose(got, marlin(d, v, 800, u, u, stop), rtol=1e-6, atol=1e-7)
    one = np.array([[1.0, 0]])
    assert motion.seconds(np.array([100.0]), np.array([40.0]), 800, one, one, np.array([True]))[0] == pytest.approx(2.55)
    assert motion.seconds(np.array([1.0]), np.array([120.0]), 800, one, one, np.array([True]))[0] == pytest.approx(2 * math.sqrt(1 / 800))


def test_times_and_places():
    j, s = recorded(G[0])
    p = make_program(j, s)
    moves, waits, state = replay(p.lines)
    assert len(p.at) == len(p.lines) and (np.diff(p.at) >= -1e-9).all() and p.at[-1] == pytest.approx(p.seconds)
    assert state["acceleration"] == s.acceleration
    assert p.seconds > waits + sum(math.hypot(a[0] - b[0], a[1] - b[1]) / b[2] for a, b in zip(moves, moves[1:]))      # no quicker than its speeds
    assert p.position(0)[:3] == (-29, -6, -1) and p.position(p.seconds + 5)[:2] == (0, 0)
    for n in range(0, len(moves), 997):                                    # at the time a line is done the pen is where the line ends
        x, y, f, angle, i = moves[n]
        if n + 1 == len(moves) or moves[n + 1][4] != i:
            assert np.allclose(p.position(p.at[i])[:2], (x, y), atol=.011), p.lines[i]
    assert p.changes == sum(1 for q in j if len(q)) and p.strokes == sum(len(q) for q in j)
    assert p.drawn == pytest.approx([q.length() for q in j], rel=.002)
    held = {p.position(t)[2] for t in np.linspace(0, p.seconds, 2000)}
    assert held == {-1} | {i for i, q in enumerate(j) if len(q)}
    assert p.time_of_line(-1) == 0 and p.time_of_line(len(p.lines) + 5) == p.at[-1]
    size = len(p.text())
    assert p.line_of_byte(0) == 0 and p.line_of_byte(size) == len(p.lines) and p.text().endswith("\n") and p.text().isascii()
    assert max(map(len, p.lines)) < 96


def test_no_wait_no_pause():
    """The plotter waits .3 s for the servo by itself, so the extra wait can be 0."""
    p = make_program(job([[10, 5], [10, 60]]), Settings(servo_wait=0))
    assert not any(l.startswith("G4") for l in p.lines) and p.lift == ["M280 P0 S90", "M280 P0 S-1"]
    slow = make_program(job([[10, 5], [10, 60]]), Settings(servo_wait=1000))
    assert slow.seconds - p.seconds == pytest.approx(3)                    # up at the start, down, up


def test_nothing_to_draw():
    for j in ([EMPTY] * 4, job([[5, 5], [5, 5]])):
        p = make_program(j, Settings())
        assert p.strokes == 0 and p.seconds >= 0 and p.position(1)[2] == -1


def test_lines_end_at_the_edge_of_the_paper():
    t = np.linspace(0, 2 * np.pi, 73)
    ring = np.stack((np.cos(t), np.sin(t)), axis=1) * 10
    q = Lines.of([ring + (50, 50), ring + (0, 50), ring + (100, 80), ring + (-20, 50), np.array([[-5, 10], [105, 10.0]]), np.array([[-5, 3], [3, -5.0]]),
                  np.array([[5, 5], [5, -9], [7, -9], [7, 5.0]]), np.array([[-.01, 5], [100.01, 5]])])
    c = crop(q, 100, 80)
    assert (c.points >= 0).all() and (c.points <= (100, 80)).all()
    assert np.array_equal(c[0], q[0]) and [len(c), len(crop(q.pick([0]), 100, 80))] == [8, 1]
    want = [q[0]] + [l for l in q][1:3]
    assert c.length() == pytest.approx(2 * np.pi * 10 * (1 + .5 + .25) + 100 + 10 + 100, abs=.3) and want
    inside = ((q.points >= 0) & (q.points <= (100, 80))).all(axis=1)
    assert all(np.abs(c.points - p).sum(axis=1).min() < 1e-9 for p in q.points[inside])


def fitted(*lines):
    """What arcs.fit() makes of some lines: for each a list of (number of the last point, centre or None, angle)."""
    last = np.cumsum([len(l) for l in lines]) - 1
    first = last + 1 - [len(l) for l in lines]
    moves = [(e, c if w else None, w) for e, c, w in zip(*arcs.fit(np.concatenate(lines), first, last))]
    return [[(e - a, c, w) for e, c, w in moves if a < e <= b] for a, b in zip(first, last)]


def test_arcs_stay_close():
    t = np.linspace(0, 2 * np.pi, 200)
    curves = [np.stack((100 + 40 * np.cos(t), 100 + 40 * np.sin(t)), axis=1), np.stack((50 + t * 20, 100 + 15 * np.sin(2 * t)), axis=1),
              np.stack((100 + 3 * t * np.cos(3 * t), 100 + 3 * t * np.sin(3 * t)), axis=1), np.stack((t * 40, t * 10), axis=1),
              np.array([[0, 0], [50, 0], [50, 50], [0, 50], [0, 0.0]]), np.array([[0, 0], [5, 0], [9, 3], [9.5, 8.0]])]
    curves += [np.cumsum(np.random.default_rng(k).normal(0, .3, (300, 2)), axis=0) for k in range(5)]
    curves = [np.round(c, 2) for c in curves]
    together = fitted(*curves, np.array([[1, 1], [2, 2.0]]), np.array([[1, 1], [2, 2], [3, 2.0]]))
    assert [len(m) for m in together[-2:]] == [1, 2]
    for c, among in zip(curves, together):
        parts, at = fitted(c)[0], 0
        assert repr(parts) == repr(among)                   # the lines around it make no difference
        for end, center, sweep in parts:
            q, chord = c[at:end + 1], c[end] - c[at]
            if center is None:
                v = q - c[at]
                assert np.abs(v[:, 0] * chord[1] - v[:, 1] * chord[0]).max() <= .0301 * max(np.hypot(*chord), 1e-9)
            else:
                o = c[at] + center
                rad = np.hypot(*(c[at] - o))
                mid = np.concatenate((q, (q[1:] + q[:-1]) / 2))
                assert np.abs(np.hypot(*(mid - o).T) - rad).max() <= .0601 and abs(sweep) < math.radians(331) and end - at >= 3
            at = end
        assert at == len(c) - 1
    many = [len(m) for m in together]
    assert many[0] <= 3 and many[1] < 40 and many[3] == 1 and many[4] == 4


def test_arcs_make_smaller_files_of_the_same_drawing():
    s = Settings()
    sheet = s.sheet()
    page = write("Dober dan! Pišem s strojem.\n" * 4, Hand(), sheet)[0]
    rings = trace(samples()[7].sampler(sheet.w, sheet.h), sheet, s.rack(), Style("circles", 30))
    for j in ([EMPTY, EMPTY, EMPTY, page], rings):
        plain, small = make_program(j, s, arcs=False), make_program(j, s)
        assert len(small.text()) < .75 * len(plain.text()) and small.seconds == pytest.approx(plain.seconds, rel=.04)
        assert small.strokes == plain.strokes and small.drawn == pytest.approx(plain.drawn, rel=.01)
        a = [m for m in replay(small.lines)[0] if m[3] == s.pen_down]
        b = [m for m in replay(plain.lines)[0] if m[3] == s.pen_down][:1500]
        path = np.array([m[:2] for m in replay(plain.lines)[0]])
        n = [i for i, m in enumerate(replay(plain.lines)[0])]
        for m in a[:400]:
            near = path[np.argsort(np.abs(path - m[:2]).sum(axis=1))[:1]]
            assert np.abs(near - m[:2]).max() < 1
        assert a[-1][:2] == pytest.approx([p for p in replay(plain.lines)[0] if p[3] == s.pen_down][-1][:2]) and b and n


@pytest.mark.parametrize("i,mode", [(0, "circles"), (0, "pixel"), (5, "contour")])
def test_a_change_of_style_is_quick(i, mode):
    """From the picture to the finished G-code with the default detail: that long the window goes on showing the drawing before it."""
    s, detail = Settings(), DETAIL[mode][2]
    sheet, picture = s.sheet(), samples()[i]
    t = time.perf_counter()
    make_program(trace(picture.sampler(sheet.w, sheet.h), sheet, s.rack(), Style(mode, detail)), s)
    assert time.perf_counter() - t < 4


def test_quick_enough():
    j, s = recorded(G[0])
    t = time.perf_counter()
    make_program(j, s)
    a = time.perf_counter() - t
    page = write("Dober dan! Pišem s strojem na papir.\n" * 40, Hand(size=4, gap=1.6), s.sheet())[0]
    t = time.perf_counter()
    make_program([EMPTY, EMPTY, EMPTY, page], s)
    b = time.perf_counter() - t
    assert a < .6 and b < 1.5, (a, b)
