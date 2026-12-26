"""The plotter from above: where things are, and whether the lines on it look like ink on paper."""
import threading
import time
from dataclasses import replace

import numpy as np
import pytest
import tour
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QTest

from drawing_robot.core.lines import EMPTY, Lines
from drawing_robot.core.picture import samples
from drawing_robot.core.program import DOWN, make_program
from drawing_robot.core.settings import Settings
from drawing_robot.core.shapes import Shape, trace_shapes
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


# ----- shapes and what the mouse does with them

LYING = [{}, {"paper": "A4"}, {"paper": "A4", "portrait": True}, {"paper": "A5", "portrait": True, "turn": "ccw"}, {"paper": "A4", "y_switch": "back"}]


@pytest.mark.parametrize("setup", LYING)
def test_shapes_lie_where_their_lines_will_be(sheet, setup):
    s = Settings(**setup)
    w, h = s.sheet().w, s.sheet().h
    shapes = [Shape("line", w * .3, h * .2, w * .3, 20, 3), Shape("circle", w * .7, h * .3, w * .2, width=3, colour=(100, 0, 0, 0)),
              Shape("square", w * .98, h * .9, w * .3, 10, 3, copies=2, dx=-w * .4)]              # the first one goes past the edge
    sheet.show_settings(s)
    dark = lambda: pixels(sheet.grab().toImage().convertToFormat(QImage.Format.Format_RGB32)).min(2)[tuple(
        slice(int(a) + 3, int(b) - 3) for a, b in ((sheet.frame.top(), sheet.frame.bottom()), (sheet.frame.left(), sheet.frame.right())))] < 120
    sheet.show_drawing(Drawing(make_program(trace_shapes(shapes, s.rack()), s), s))
    lines = dark()
    sheet.show_picture(None, False)
    sheet.hold(shapes)
    themselves = dark()
    assert lines.sum() > 500 and (lines & themselves).sum() > .9 * max(lines.sum(), themselves.sum())


def test_a_shape_has_the_colour_its_pens_make(sheet):
    f, s = sheet.frame, Settings()
    sheet.show_settings(s)
    for colour_, look in (((100, 0, 100, 0), lambda c: c.green() > c.red() + 40 and c.green() > c.blue() + 40), ((0, 50, 0, 0), lambda c: c.red() > 200 > c.green() > 100),
                          ((0, 0, 0, 100), lambda c: c.lightness() < 80), ((0, 0, 0, 0), lambda c: c.lightness() == 255)):
        sheet.hold([Shape("line", 210, 148.5, 100, width=20, colour=colour_)])
        assert look(colour(sheet, f.center().x(), f.center().y())), colour_
    sheet.hold([Shape("circle", 210, 148.5, 100)], 0)
    c = colour(sheet, f.center().x(), f.center().y())       # the dot in the middle of the chosen one
    assert c.blue() > c.red() + 100


def test_the_shapes_that_stay_are_kept_as_a_picture_but_never_an_old_one(sheet):
    """Whatever changes, the sheet looks as if it were painted for the first time."""
    a, b, c = Shape("circle", 120, 120, 120, width=3), Shape("square", 200, 150, 90, width=4, copies=3, dx=30, colour=(0, 100, 0, 0)), Shape("line", 300, 150, 150, 45, 5)
    all_, on, side = [a, b, c], [True, False, True, True], {"paper": "A4"}
    look = lambda v: pixels(v.grab().toImage().convertToFormat(QImage.Format.Format_RGB32))
    for n, (shapes, ring, setup, zoom) in enumerate((       # one thing changes from each to the next
            (all_, 0, {}, 1), (all_, 1, {}, 1), (all_, -1, {}, 1), ([a, b], -1, {}, 1), ([b, a], -1, {}, 1), ([b, replace(a, x=140)], -1, {}, 1), (all_, 0, {}, 1),
            (all_, 0, {"on": on}, 1), (all_, 0, {}, 1), (all_, 0, {}, 3), (all_, 0, {}, 1), (all_, 0, side, 1), (all_, 0, {**side, "portrait": True}, 1),
            (all_, 0, {**side, "portrait": True, "turn": "ccw"}, 1), (all_, 0, {**side, "portrait": True, "turn": "ccw", "y_switch": "back"}, 1))):
        fresh = SheetView()
        fresh.resize(sheet.size())
        fresh.box = QRectF(sheet.box)
        for v in (sheet, fresh):
            v.show_settings(Settings(**setup))
            v.zoom_to(zoom)
            v.hold(shapes, ring)
        assert (look(sheet) == look(fresh)).all(), n
        fresh.close()


def test_copies_cover_each_other_in_one_colour_and_mix_in_several(sheet):
    f, seen = sheet.frame, []
    shape = Shape("line", 210, 148.5, 100, width=20, colour=(100, 0, 0, 0))
    for s in (shape, replace(shape, copies=3), replace(shape, copies=3, dcolour=(0, 50, 0, 0))):
        for ring in (-1, 0):                                # choosing a shape doesn't change its colour
            sheet.hold([s], ring)
            seen.append(colour(sheet, f.center().x() + 30, f.center().y()))
    assert seen[0] == seen[1] == seen[2] == seen[3] and seen[4] == seen[5] and seen[4].green() < seen[0].green() - 60


def heard(sheet):
    """Everything the sheet says while the mouse is at work."""
    got = []
    for name in ("picked", "held", "moved", "turned"):
        getattr(sheet, name).connect(lambda *a, name=name: got.append((name, *a)))
    return got


def drag(sheet, a, b, let_go=True):
    QTest.mousePress(sheet, Qt.MouseButton.LeftButton, pos=a.toPoint())
    for k in (.3, .7, 1):
        QTest.mouseMove(sheet, (a + (b - a) * k).toPoint())
    if let_go:
        QTest.mouseRelease(sheet, Qt.MouseButton.LeftButton, pos=b.toPoint())


@pytest.mark.parametrize("setup", LYING)
def test_a_shape_is_dragged(sheet, setup):
    s = Settings(**setup)
    sheet.show_settings(s)
    h, paper = s.sheet(), sheet.paper()
    m = paper.width() / h.bed_w
    at = lambda x, y: paper.topLeft() + QPointF(*h.to_bed((x, y))) * m
    sheet.hold([Shape("square", 30, 30, 20), Shape("circle", 100, 90, 40), Shape("line", 100, 20, 10, copies=4, dx=15)], 0)
    got = heard(sheet)
    drag(sheet, at(100, 110), at(112, 104))                 # taken by its line, not by its middle
    assert got[:2] == [("picked", 1), ("held", True)] and got[-1] == ("held", False)
    assert got[-2][0] == "moved" and got[-2][1:] == pytest.approx((112, 84), abs=1) and all(v == round(v) for v in got[-2][1:])
    got.clear()
    drag(sheet, at(130, 20), at(130, 30))                   # one of its copies: the first one moves as far
    assert got[0] == ("picked", 2) and got[-2][1:] == pytest.approx((100, 30), abs=1)
    got.clear()
    QTest.mouseClick(sheet, Qt.MouseButton.LeftButton, pos=at(30, 40).toPoint())
    assert got == [("picked", 0)]                           # only chosen, not moved
    got.clear()
    drag(sheet, at(60, 60), at(70, 60))
    assert got == [] and sheet.pan == (0, 0)
    sheet.zoom_to(2, at(60, 60))
    before = sheet.pan
    drag(sheet, at(60, 60), at(90, 60))                     # beside the shapes the enlarged sheet moves
    assert got == [] and sheet.pan != before


@pytest.mark.parametrize("setup", LYING)
def test_a_model_is_turned_by_dragging(sheet, setup):
    s = Settings(**setup)
    sheet.show_settings(s)
    sheet.hold([], turns=True)
    got, h, paper = heard(sheet), s.sheet(), sheet.paper()
    m = paper.width() / h.bed_w
    a, b = (paper.topLeft() + QPointF(*h.to_bed(p)) * m for p in ((50, 60), (90, 80)))
    drag(sheet, a, b)
    assert got[0] == ("held", True) and got[-1] == ("held", False)
    assert np.sum([g[1:] for g in got[1:-1]], axis=0) == pytest.approx((40, 20), abs=1)
    got.clear()
    sheet.zoom_to(3)
    before = sheet.pan
    drag(sheet, a, b)
    assert got == [] and sheet.pan != before                # enlarged, it is the sheet that moves


def test_the_cursor_says_what_can_be_dragged(sheet):
    def over(x, y):
        QTest.mouseMove(sheet, (sheet.paper().topLeft() + QPointF(x, y) * sheet.scale()[1] / sheet.zoom).toPoint())
        return sheet.cursor().shape()
    C = Qt.CursorShape
    assert over(100, 100) == C.ArrowCursor
    sheet.hold([Shape("circle", 100, 100, 40)], 0)
    assert over(100, 120) == C.SizeAllCursor and over(200, 200) == C.ArrowCursor
    sheet.hold([], turns=True)
    assert over(100, 100) == C.OpenHandCursor
    QTest.mousePress(sheet, Qt.MouseButton.LeftButton, pos=sheet.frame.center().toPoint())
    assert sheet.cursor().shape() == C.ClosedHandCursor
    QTest.mouseRelease(sheet, Qt.MouseButton.LeftButton, pos=sheet.frame.center().toPoint())
    assert sheet.cursor().shape() == C.OpenHandCursor
    sheet.hold([])
    assert over(100, 100) == C.ArrowCursor
    sheet.zoom_to(2)
    assert over(100, 100) == C.OpenHandCursor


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


def in_frame(sheet):
    f = sheet.frame
    return pixels(sheet.grab().toImage().convertToFormat(QImage.Format.Format_RGB32))[int(f.top()) + 1:int(f.bottom()) - 1, int(f.left()) + 1:int(f.right()) - 1]


def test_a_heavy_drawing_moves_smoothly(sheet):
    """While it is dragged, zoomed or the window gets another size, the picture that is there moves along. It is sharp again as soon as it rests."""
    d, took = picture(0, 80, "circles"), []
    sheet.show_drawing(d)
    sheet.grab()
    sheet.zoom_to(2)
    for k in range(18):
        if k % 3 == 0:
            sheet.zoom_to(sheet.zoom * 1.04)
        elif k % 3 == 1:
            sheet._pan_to(sheet.zoom, sheet.pan[0] + 3, sheet.pan[1] + 2)
        else:
            sheet.set_box(36, 20, 880 - k)
        t = time.perf_counter()
        sheet.grab()
        took.append(time.perf_counter() - t)
    assert np.median(took) < .025
    rough = in_frame(sheet)
    assert tour.wait(lambda: not sheet.rough, 2)
    sharp, other = in_frame(sheet), SheetView()
    other.resize(sheet.size())
    other.set_box(*(sheet.box.x(), sheet.box.y(), sheet.box.width()))
    other.zoom, other.pan = sheet.zoom, sheet.pan
    other.show_drawing(d)
    assert np.array_equal(sharp, in_frame(other))
    assert np.abs(rough - sharp).mean() < 20 and np.abs(np.roll(rough, 60, axis=0) - sharp).mean() > 1.3 * np.abs(rough - sharp).mean()


@pytest.mark.parametrize("zoom, by", [(1, (0, 0)), (2, (0, 0)), (2, (6, -4)), (3, (40, 20)), (6, (0, 0)), (1.3, (-9, 3))])
@pytest.mark.parametrize("y_switch", ["front", "back"])
def test_the_moved_picture_is_in_the_right_place(sheet, y_switch, zoom, by):
    """Five blocks of lines: each must be where it is when the drawing is sharp again, also in the parts that were outside before."""
    s, at = Settings(y_switch=y_switch), [(120, 90), (230, 90), (150, 180), (260, 190), (205, 142)]
    d = Drawing(make_program([EMPTY] * 3 + [Lines.of([np.array([[x + i / 3, y], [x + i / 3, y + 9.0]]) for x, y in at for i in range(12)])], s), s)
    sheet.show_settings(s)
    sheet.show_drawing(d)
    sheet.grab()                                            # all of the sheet
    sheet.zoom_to(1.8)
    sheet.grab()
    sheet._ink.took = 1                                     # as if that had taken a second
    sheet.zoom_to(zoom)
    sheet._pan_to(sheet.zoom, sheet.pan[0] + by[0], sheet.pan[1] + by[1])
    assert sheet.rough
    rough = 765 - in_frame(sheet).sum(2)
    assert tour.wait(lambda: not sheet.rough, 2)
    sharp = 765 - in_frame(sheet).sum(2)
    m, seen = sheet.scale()[1], 0
    for x, y in at:
        x, y = (x - sheet.pan[0]) * m, (y - sheet.pan[1]) * m
        x0, x1, y0, y1 = (round(v) for v in (x - 2 * m, x + 6 * m, y - 2 * m, y + 11 * m))
        if x0 >= 0 and y0 >= 0 and x1 <= sharp.shape[1] and y1 <= sharp.shape[0]:
            seen += 1
            a, b = rough[y0:y1, x0:x1], sharp[y0:y1, x0:x1]
            assert a.sum() == pytest.approx(b.sum(), rel=.06)
            for axis in (0, 1):
                n = np.arange(a.shape[axis])
                assert (a.sum(1 - axis) * n).sum() / a.sum() == pytest.approx((b.sum(1 - axis) * n).sum() / b.sum(), abs=.4)
    assert seen


def test_the_moved_picture_never_shows_too_much(sheet):
    """Neither lines that the pen has not drawn yet, nor those of the drawing before."""
    d, other = hatch(2, 30), hatch(.1, 70)                  # lines from 50 to 108 mm; more lines, but only down to 57 mm
    ink = lambda: (765 - in_frame(sheet).sum(2))[round((58 - sheet.pan[1]) * sheet.scale()[1]):].sum()
    for drawing, at in ((d, 0.0), (other, None)):
        sheet.zoom_to(1)
        sheet.show_drawing(d)
        sheet.grab()                                        # all lines, on the whole sheet
        sheet.zoom_to(4, QPointF(sheet.frame.right(), sheet.frame.bottom()))
        assert ink() == 0
        sheet.show_drawing(drawing, at)
        if drawing is other:                                # Python may give a new program the place of one that is gone
            sheet._whole = ((id(other.program), *sheet._whole[0][1:]), *sheet._whole[1:]) if sheet._whole[0] else sheet._whole
        sheet.grab()
        sheet._ink.took = 1
        sheet._pan_to(4, 60, 40)
        assert sheet.rough and ink() == 0
        tour.wait(lambda: not sheet.rough, 2)
        assert ink() == 0


def test_a_light_drawing_is_always_sharp(sheet):
    sheet.show_drawing(hatch(2, 10))
    sheet.grab()
    sheet.zoom_to(2)
    assert not sheet.rough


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


def test_a_patient_one_ends_what_it_began():
    """While a model is being turned, every picture that is ready is shown."""
    tour.start().close()
    t, got, started = Tracer(patient=True), [], threading.Event()
    t.ready.connect(got.append)

    def slow(check):
        started.set()
        time.sleep(.1)
        check()
        return "first"
    t.ask(slow)
    assert started.wait(2)
    for i in range(5):
        t.ask(lambda check, i=i: f"new {i}")
    assert tour.wait(lambda: len(got) > 1, 3) and got == ["first", "new 4"] and not t.busy
    t.ask(lambda check: time.sleep(.05) or "dropped")
    t.drop()
    tour.wait(most=.15)
    assert got == ["first", "new 4"] and not t.busy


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
