"""The plotter from above: where things are, and whether the lines on it look like ink on paper."""
import threading
import time

import numpy as np
import pytest
import tour
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor

from drawing_robot.core.lines import EMPTY, Lines
from drawing_robot.core.picture import samples
from drawing_robot.core.program import DOWN, make_program
from drawing_robot.core.settings import Settings
from drawing_robot.core.styles import Style, trace
from drawing_robot.ui.sheet_view import Drawing, Ink, SheetView, looks
from drawing_robot.ui.worker import Tracer


@pytest.fixture
def sheet():
    tour.start().close()                                    # for the fonts and colours
    v = SheetView()
    v.resize(960, 640)
    v.set_box(36, 20, 888)
    v.show()
    yield v
    v.close()


def hatch(step, n=40, slot=3, slope=0.0, **setup):
    """n lines beside each other, `step` mm apart."""
    s = Settings(**setup)
    ls = [np.array([[50.0, 50 + step * i], [150, 50 + step * i + 100 * slope]]) for i in range(n)]
    return Drawing(make_program([Lines.of(ls) if q == slot else EMPTY for q in range(4)], s), s)


def picture(n, detail, mode):
    s, style = Settings(), Style(mode=mode)
    style.detail, p, sh = detail, samples()[n], s.sheet()
    return Drawing(make_program(trace(p.sampler(sh.w, sh.h, style.fit, style.contrast), sh, s.rack(), style, picture=p), s), s)


def pixels(im):
    return np.frombuffer(im.constBits(), np.uint8).reshape(im.height(), im.bytesPerLine() // 4, 4)[:, :im.width(), 2::-1].astype(int)


def colour(widget, x, y):
    return widget.grab().toImage().pixelColor(round(x), round(y))


# ----- where things are

def test_rulers_start_at_the_front_left_corner(sheet):
    f = sheet.frame
    x0, m, y0, sy = sheet.scale()
    assert (x0, y0) == pytest.approx((f.left(), f.bottom()), abs=1.5) and sy < 0
    assert x0 + 420 * m == pytest.approx(f.right(), abs=1.5) and y0 + 297 * sy == pytest.approx(f.top(), abs=1.5)
    sheet.show_settings(Settings(y_switch="back"))          # with the switch at the back, Y counts from there
    x0, m, y0, sy = sheet.scale()
    assert y0 == pytest.approx(f.top(), abs=1.5) and sy > 0


@pytest.mark.parametrize("setup, corner, size", [
    ({"paper": "A4"}, "front", (297, 210)), ({"paper": "A4", "portrait": True}, "front", (297, 210)), ({"paper": "A6"}, "front", (148, 105)),
    ({"paper": "A5", "y_switch": "back"}, "back", (210, 148))])
def test_smaller_paper_lies_in_the_corner(sheet, setup, corner, size):
    sheet.show_settings(Settings(**setup))
    p, f, m = sheet.paper(), sheet.frame, sheet.scale()[1]
    assert p.left() == pytest.approx(f.left(), abs=1.5)
    assert (p.bottom() == pytest.approx(f.bottom(), abs=1.5)) if corner == "front" else (p.top() == pytest.approx(f.top(), abs=1.5))
    assert (p.width() / m, p.height() / m) == pytest.approx(size, abs=.6)


def test_the_slot_of_the_pen_in_use_is_empty(sheet):
    d = hatch(2, slot=1)
    g = d.program
    sheet.show_settings(d.settings)
    x0, m, y0, sy = sheet.scale(still=True)
    rack = d.settings.place()
    dot = lambda i: colour(sheet, x0 + rack.slot_x * m, y0 + rack.slot_y(i) * sy)
    magenta, cyan = QColor(d.settings.rack().pens[1].color), QColor(d.settings.rack().pens[0].color)
    sheet.show_drawing(d, 0.0)
    assert dot(1) == magenta and dot(0) == cyan
    while_drawing = float(g.t[np.flatnonzero(g.kind == DOWN)[3]])
    sheet.show_time(while_drawing)
    assert dot(1) != magenta and dot(0) == cyan
    assert sheet.slots[1].accessibleName() == "Slot 2, Magenta, drawing now"
    sheet.show_time(g.seconds)
    assert dot(1) == magenta


def test_the_drawing_is_the_right_way_round(sheet):
    """A line near the top of the picture is near the back of the machine, at the top of the window."""
    s = Settings()
    d = Drawing(make_program([EMPTY] * 3 + [Lines.of([np.array([[20.0, 10], [400, 10]])])], s), s)
    sheet.show_drawing(d)
    im, f = pixels(sheet.grab().toImage().convertToFormat(sheet.grab().toImage().Format.Format_RGB32)), sheet.frame
    part = im[int(f.top()) + 2:int(f.bottom()) - 2, int(f.left()) + 2:int(f.right()) - 2].sum(2)
    y, x = np.nonzero(part < 600)
    assert abs(y.mean() - 10 * sheet.scale()[1]) < 4 and x.min() == pytest.approx(20 * sheet.scale()[1], abs=4)


# ----- zoom

def test_zoom_keeps_the_point_under_the_mouse(sheet):
    def machine(at):
        x0, m, y0, sy = sheet.scale()
        return (at.x() - x0) / m, (at.y() - y0) / sy
    f = sheet.frame
    at = QPointF(f.left() + f.width() * .3, f.top() + f.height() * .6)
    before = machine(at)
    for z in (2, 5, 16, 3):
        sheet.zoom_to(z, at)
        assert machine(at) == pytest.approx(before, abs=.05)
    sheet.zoom_to(1)
    assert sheet.pan == (0, 0)
    sheet.zoom_to(4, QPointF(f.left(), f.top()))
    assert sheet.pan == pytest.approx((0, 0), abs=.01)      # never past the edge
    said = []
    sheet.zoomed.connect(said.append)
    for _ in range(20):
        sheet.zoom_step(1)
    assert sheet.zoom == 16 and said[-1] == 16
    for _ in range(20):
        sheet.zoom_step(-1)
    assert sheet.zoom == 1


# ----- ink

@pytest.mark.parametrize("m", [.93, 1.7, 2.5, 3.4, 7, 14])
@pytest.mark.parametrize("step, slope", [(.4, 0), (.43, .37), (1.1, .37), (3, 0)])     # the first two: side by side
def test_ink_covers_as_much_as_the_pen_would(m, step, slope):
    tour.start().close()
    d = hatch(step, slope=slope)
    size = int(200 * m), int(160 * m)
    im = Ink().upto(len(d.program.xy), d.program, [("#000000", .4, 1.0)] * 4, (-20 * m, m, 280 * m, -m), size, False)
    ink = (255 - pixels(im)[..., 0]).sum() / 255 / m / m
    real = sum(d.program.drawn) * .4
    assert ink == pytest.approx(real, rel=.03)


def test_solid_areas_are_even(m=1.7):
    """No stripes where one frame of the player ended and the next began."""
    tour.start().close()
    d, ink = hatch(.43, 100, slope=.37), Ink()
    args = d.program, looks(d.settings.rack()), (0, m, 297 * m, -m), (int(300 * m), int(300 * m)), False
    for n in range(1, len(d.program.xy), 7):
        ink.upto(n, *args)
    played = pixels(ink.upto(len(d.program.xy), *args))
    middle = played[int((297 - 50 - 37 - 20) * m):int((297 - 50 - 10) * m), int(80 * m):int(120 * m)]
    whole = pixels(Ink().upto(len(d.program.xy), *args))
    assert np.abs(played - whole).max() <= 6
    assert middle.std() < 14


@pytest.mark.parametrize("n, detail, mode", [(6, 40, "pixel"), (3, 60, "contour"), (7, 40, "circles")])
def test_it_looks_the_same_played_and_whole_and_like_the_picture(n, detail, mode):
    tour.start().close()
    d, m = picture(n, detail, mode), 1.7
    size = int(420 * m), int(297 * m)
    args = d.program, looks(d.settings.rack()), (0, m, 297 * m, -m), size, False
    whole, ink = pixels(Ink().upto(len(d.program.xy), *args)), Ink()
    for k in range(1, 61):
        ink.upto(max(1, d.program.position(d.program.seconds * k / 60)[4]), *args)
    played = pixels(ink.upto(len(d.program.xy), *args))
    assert np.abs(played.mean((0, 1)) - whole.mean((0, 1))).max() < 1.5
    if mode == "pixel":                                     # the colours of the inks together come near those of the picture
        real = samples()[n].sampler(420, 297, False, 1.0)(42, 30).astype(float).reshape(30, 42, 3)
        seen = whole[:30 * 16, :42 * 17].reshape(30, 16, 42, 17, 3).mean((1, 3))
        assert np.corrcoef(real.ravel(), seen.ravel())[0, 1] > .85


def test_inks_mix_as_on_paper():
    """Yellow over cyan is green, whichever comes first."""
    tour.start().close()
    s = Settings()
    a, b = np.array([[50.0, 50], [150, 50]]), np.array([[50.0, 50], [150, 50]])
    for first, second in ((0, 2), (2, 0)):
        job = [Lines.of([a if q == first else b]) if q in (first, second) else EMPTY for q in range(4)]
        g = make_program(job, s)
        im = pixels(Ink().upto(len(g.xy), g, [(p.color, 8.0, 1.0) for p in s.rack().pens], (0, 2, 594, -2), (400, 200), False))
        r, green, blue = im[100, 200]
        assert green > r + 40 and green > blue


def test_a_heavy_drawing_plays_smoothly():
    tour.start().close()
    d, m = picture(7, 160, "circles"), 2.4
    args = d.program, looks(d.settings.rack()), (0, m, 297 * m, -m), (int(420 * m), int(297 * m)), False
    ink, took = Ink(), []
    for k in range(1, 121):
        n = max(1, d.program.position(d.program.seconds * k / 600)[4])
        t = time.perf_counter()
        ink.upto(n, *args)
        took.append(time.perf_counter() - t)
    assert np.median(took) < .008                           # 60 pictures a second leave 16 ms for everything


@pytest.mark.parametrize("scale", ["back", "front"])
def test_moves_with_the_pen_up_are_shown_on_request(sheet, scale):
    d = hatch(6, 10, y_switch=scale)
    sheet.show_settings(d.settings)
    sheet.show_drawing(d)
    before = sheet.grab().toImage()
    sheet.travel = True
    sheet.update()
    assert sheet.grab().toImage() != before


# ----- working things out beside the window

def test_only_the_newest_wish_counts():
    tour.start().close()
    t, got, started = Tracer(), [], threading.Event()
    t.ready.connect(got.append)

    def slow(check):
        started.set()
        for _ in range(500):
            check()
            time.sleep(.004)
        return "old"
    t.ask(slow)
    assert started.wait(2)
    for i in range(5):
        t.ask(lambda check, i=i: f"new {i}")
    assert t.busy
    assert tour.wait(lambda: got, 3)
    tour.wait(most=.1)
    assert got == ["new 4"] and not t.busy


def test_a_failure_is_told_and_the_next_wish_works():
    tour.start().close()
    t, got, bad = Tracer(), [], []
    t.ready.connect(got.append)
    t.failed.connect(bad.append)
    t.ask(lambda check: 1 / 0)
    assert tour.wait(lambda: bad, 3) and isinstance(bad[0], ZeroDivisionError) and not t.busy
    t.ask(lambda check: "fine")
    assert tour.wait(lambda: got, 3) and got == ["fine"]
    t.ask(lambda check: time.sleep(.05) or "dropped")
    t.drop()
    tour.wait(most=.15)
    assert got == ["fine"] and not t.busy
