"""The whole program: the real window with a pretend plotter."""
import os
import threading
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import tour
from PIL import Image, ImageDraw
from PySide6.QtCore import QMimeData, QPoint, QPointF, QRect, Qt, QUrl
from PySide6.QtGui import QAccessible, QDropEvent, QFontMetrics, QFontMetricsF
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QAbstractButton, QApplication, QComboBox, QLabel, QLineEdit, QScrollArea, QSlider
from test_sources import binary_stl, cube, route_files

from drawing_robot.core.program import DOWN, RACK, UP
from drawing_robot.core.settings import Settings
from drawing_robot.link import usb
from drawing_robot.ui import controls, settings_view, sheet_view, steps, theme, window
from drawing_robot.ui.controls import Number
from drawing_robot.ui.window import Window
from drawing_robot.ui.work import Work

K = Qt.Key


@pytest.fixture(autouse=True)
def alone(tmp_path, monkeypatch):
    """Each test in a folder of its own: that is where the pretend plotter's COM5 is."""
    monkeypatch.chdir(tmp_path)


@pytest.fixture
def win():
    w = tour.start()
    w.plug = tour.Plug(w)
    yield w
    if w.over:
        w.over.close_it()
    job = w.work.job
    if job and w.work.running:
        job.stop()
        w.plug.pull()
        job.wait(3)
    w.plug.pull()
    w.work.job = None
    w.close()


def photo(name="photo.png", size=(300, 200)):
    im = Image.new("RGB", size, "white")
    d = ImageDraw.Draw(im)
    d.ellipse((60, 40, 160, 140), fill="#e06030")
    d.rectangle((180, 60, 260, 150), fill="#204080")
    im.save(name)
    return str(Path(name).resolve())


def drawn(w, path=None):
    """Opens a small picture and waits for its drawing."""
    w.work.detail[1] = 40
    w.open(path or photo())
    assert tour.wait(tour.finished(w.work))
    return w.work.drawing.program


def words(w):
    """Everything that is written in the column now."""
    page = w.pages[w.at]
    return " | ".join(l.text().replace("\u00a0", " ") for part in (page.scroll, page.foot) for l in part.findChildren(QLabel) if l.isVisible())


def commands(program):
    return [c for l in program.lines if (c := l.split(";")[0].strip())]


# ----- how it looks

def flaws(w):
    """What is wrong with the window as it is now: cut or missing words, parts too small to hit or on top of each other."""
    out, cut = [], []

    def spy(real):
        def write(p, text, x, y, wide, h, colour, size=15, weight=500, align="left", even=False):
            if QFontMetrics(theme.font(size, weight, even)).horizontalAdvance(text) > wide + 1:
                cut.append(text)
            real(p, text, x, y, wide, h, colour, size, weight, align, even)
        return write
    modules = [m for m in (controls, settings_view, sheet_view, steps, window)]
    before = [m.write for m in modules]
    for m, real in zip(modules, before):
        m.write = spy(real)
    try:
        w.grab()
    finally:
        for m, real in zip(modules, before):
            m.write = real
    out += [f"cut off: {t!r}" for t in cut]
    top = w.over.panel if w.over else w
    inside = lambda a: QRect(a.mapTo(w, QPoint(0, 0)), a.size())

    def seen(a):
        r, up = inside(a), a.parentWidget()
        while up is not None and up is not w:
            if isinstance(up, QScrollArea):
                r = r & inside(up)
            up = up.parentWidget()
        return r
    for l in top.findChildren(QLabel):
        if l.isVisible() and l.text():
            if l.heightForWidth(l.width()) > l.height() + 1 or QFontMetricsF(l.font()).horizontalAdvance(max(l.text().split(" "), key=len)) > l.width() + 1:
                out.append(f"no room for {l.text()!r}")
    for n in top.findChildren(Number):
        if n.isVisible() and QFontMetricsF(n.font()).horizontalAdvance(n.text()) + 4 > n.lineEdit().width():
            out.append(f"no room for the number {n.text()!r}")
    parts = [b for kind in (QAbstractButton, QSlider, QLineEdit, QComboBox) for b in top.findChildren(kind) if b.isVisible() and not seen(b).isEmpty()]
    for b in parts:
        r = inside(b)
        name = b.accessibleName() if isinstance(b, QComboBox) else QAccessible.queryAccessibleInterface(b).text(QAccessible.Text.Name)
        if not name and not isinstance(b.parentWidget(), Number):
            out.append(f"no name: {type(b).__name__} at {r}")
        if b.width() < 24 or b.height() < 24:
            out.append(f"too small: {name} {b.width()}×{b.height()}")
        if r.left() < 0 or r.right() > w.width():
            out.append(f"outside the window: {name}")
        if seen(b) != r and not any(isinstance(a, QScrollArea) and a.isAncestorOf(b) for a in top.findChildren(QScrollArea)):
            out.append(f"half hidden: {name}")
        if not any(isinstance(a, QScrollArea) and a.isAncestorOf(b) for a in top.findChildren(QScrollArea)) and r.bottom() > w.height():
            out.append(f"below the window: {name}")
    for i, a in enumerate(parts):
        for b in parts[i + 1:]:
            both = seen(a).adjusted(3, 3, -3, -3) & seen(b).adjusted(3, 3, -3, -3)
            if both.width() > 0 and both.height() > 0 and not a.isAncestorOf(b) and not b.isAncestorOf(a):
                out.append(f"on top of each other: {a.accessibleName() or getattr(a, 'text', str)()} and {b.accessibleName() or getattr(b, 'text', str)()}")
    return out


@pytest.mark.parametrize("goes, screens", [(lambda w, look: tour.tour(w, look, detail=60), 24), (tour.others, 13)])
@pytest.mark.parametrize("size", [(880, 520), (1100, 700), (1280, 800), (1920, 1040), (360, 560), (360, 740)])
def test_every_screen_at_every_size(size, goes, screens):
    w, found, stops = tour.start(size=size), {}, []

    def look(name):
        stops.append(name)
        if bad := flaws(w):
            found[name] = bad
        if size[0] == 1100:                                 # dark is only colours, once is enough
            theme.use("dark")
            assert not w.grab().isNull()
            theme.use("light")
    goes(w, look)
    w.close()
    tour.as_phone(False)
    assert found == {} and len(stops) == screens


def test_each_step_starts_at_its_top():
    """Also after a part that had the focus went away: Qt would scroll to the next one."""
    w = tour.start(size=(880, 520))
    w.image.choices["picture"].thumbs.options[0].click()
    assert tour.wait(tour.finished(w.work))
    bar = w.style_.scroll.verticalScrollBar()
    w.go(1)
    w.style_.options.setFocus()
    w.go(2)
    w.go(1)
    assert bar.value() == 0 < bar.maximum()
    bar.setValue(60)
    w.go(0)
    w.image.tabs.options[2].click()
    w.image.choices["model"].thumbs.options[0].click()
    w.go(1)
    assert bar.value() == 0
    w.close()


# ----- pictures

def test_open_a_picture_with_special_letters(win):
    g = drawn(win, photo("š č ž.png"))
    assert win.at == 0 and win.work.title == "š č ž" and g.strokes > 10
    win.go(1)
    mode = win.work.style.mode
    QTest.mouseClick(win.style_.choices["picture"].styles.options[3], Qt.MouseButton.LeftButton)
    assert win.work.style.mode == "pixel" != mode and win.work.busy
    assert tour.wait(tour.finished(win.work)) and win.work.drawing.program is not g
    assert win.style_.next.isEnabled()


@pytest.mark.parametrize("name, data", [("not a picture.png", b"hello"), ("empty.jpg", b""), ("old.doc", b"\xd0\xcf\x11\xe0"), ("nothing.txt", b""),
                                        ("broken.docx", b"PK\x03\x04nonsense"), ("part.stl", b"nothing"), ("run.gpx", b"<gpx></gpx>"),
                                        ("run.fit", b"\x0e\x10\xd9\x07\x00\x00\x00\x00.FIT")])
def test_a_file_that_cannot_be_opened_is_explained(win, name, data):
    g = drawn(win)
    Path(name).write_bytes(data)
    win.open(str(Path(name).resolve()))
    tour.wait(most=.02)
    assert win.image.alert.isVisible() and len(win.image.alert.text.text()) > 15
    assert win.work.drawing.program is g                    # what was there stays
    win.image.choices["picture"].thumbs.options[0].click()
    assert not win.image.alert.isVisible()


def test_a_blank_picture(win):
    Image.new("RGB", (300, 200), "white").save("blank.png")
    win.open(str(Path("blank.png").resolve()))
    assert tour.wait(lambda: not win.work.busy)
    win.go(1)
    assert "There’s nothing to draw" in words(win) and not win.style_.next.isEnabled()
    win.go(3)
    assert win.at == 1                                      # further steps stay closed


def test_drop_a_file(win):
    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile(photo("dropped.png"))])
    how = (QPointF(700, 300), Qt.DropAction.CopyAction, data, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    win.dropEvent(QDropEvent(*how))
    assert tour.wait(lambda: win.work.picture is not None) and win.work.title == "dropped"


def test_changes_go_into_the_drawing(win):
    g = drawn(win)
    win.go(1)
    c = win.style_.choices["picture"]
    for change in (c.colours.options[1].click, lambda: c.detail.rail.setValue(5), lambda: c.bound["contrast"].rail.setValue(4)):
        old = win.work.drawing.program
        change()
        assert tour.wait(tour.finished(win.work)) and win.work.drawing.program is not old
    assert win.work.drawing.program.lines != g.lines
    win.go(0)
    win.image.size.options[2].click()                       # A5
    assert tour.wait(tour.finished(win.work))
    assert win.work.drawing.program.xy[:, 0].max() <= 210.01


# ----- preview

def test_play(win):
    g = drawn(win)
    win.go(2)
    p = win.player
    assert p.playing and win.focusWidget() is p.key         # it starts by itself
    assert tour.wait(lambda: p.t > .3, 5) and win.sheet.time == p.t
    QTest.keyClick(win, K.Key_Space)
    assert not p.playing
    t = p.t
    tour.wait(most=.1)
    assert p.t == t
    p.speed.options[3].click()                              # 25×
    p.go(g.seconds - 20)
    p.key.click()
    assert tour.wait(lambda: p.t == g.seconds, 10) and not p.playing
    p.key.click()                                           # again from the beginning
    assert p.playing and p.t < g.seconds
    p.play(False)
    win.preview.code.click()
    for n in (20, 21, 20, 19, 18, 0, len(g.lines) - 1):     # some of them take no time, each can still be gone to
        win.preview.listing.picked.emit(n)
        assert win.preview.listing.at == n and p.t == pytest.approx(g.time_of_line(n) if n else 0)
    win.preview._copy()
    assert QApplication.clipboard().text() == g.text()


def test_the_speeds_are_the_plotters(win, monkeypatch):
    """1× is as fast as the plotter draws and 25× is 25 times that: with the pen up, down and while it swaps pens, and on a slow PC too."""
    g, now = drawn(win), [0.0]
    win.go(2)
    monkeypatch.setattr(window, "time", SimpleNamespace(monotonic=lambda: now[0]))
    p = win.player
    for button in p.speed.options:
        button.click()
        for kind in (UP, DOWN, RACK):
            for passed in (.016, .7):                       # seconds from one picture to the next
                p.play(False)
                p.go(float(g.go[np.flatnonzero(g.kind == kind)[1]]))
                p.play(True)
                before = p.t
                now[0] += passed
                win._tick()
                assert p.t - before == pytest.approx(passed * int(button.text().rstrip("×"))), (button.text(), kind, passed)


def test_text_with_several_pages(win):
    win.image.tabs.options[1].click()
    assert not win.image.next.isEnabled()
    win.image.choices["text"].typing.setPlainText("\n".join(f"Line {i} of a long letter" for i in range(60)))
    assert tour.wait(tour.finished(win.work)) and win.work.pages > 1
    win.go(1)
    assert win.style_.choices["text"].pager.isVisible()
    first = win.work.drawing.program
    win.style_.choices["text"].pager.next.click()
    assert tour.wait(tour.finished(win.work)) and win.work.page == 1 and win.work.drawing.program is not first
    win.go(0)
    win.image.choices["text"].typing.setPlainText("Short")
    assert tour.wait(lambda: win.work.text == "Short" and tour.finished(win.work)()) and win.work.pages == 1 and win.work.page == 0


# ----- 3D models, maps and shapes

def on_sheet(w, x, y):
    """Where a place on the upright sheet, in mm, is in the part of the window that shows it."""
    v, sheet = w.sheet, w.work.settings.sheet()
    return (v.paper().topLeft() + QPointF(*sheet.to_bed((x, y))) * (v.paper().width() / sheet.bed_w)).toPoint()


def pull(w, a, b, while_held=lambda: None):
    """Takes hold of something on the sheet and drags it."""
    QTest.mousePress(w.sheet, Qt.MouseButton.LeftButton, pos=on_sheet(w, *a))
    for k in (.3, .7, 1):
        QTest.mouseMove(w.sheet, on_sheet(w, a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k))
    while_held()
    QTest.mouseRelease(w.sheet, Qt.MouseButton.LeftButton, pos=on_sheet(w, *b))


def typed(number, text):
    number.setFocus()
    number.selectAll()
    QTest.keyClicks(number, text)
    QTest.keyClick(number, K.Key_Return)


def test_open_a_model(win):
    w = win.work
    Path("kocka č.stl").write_bytes(binary_stl(cube()))
    win.open(str(Path("kocka č.stl").resolve()))
    assert w.source == "model" and w.title == "kocka č" and win.image.tabs.at == 2 and win.image.next.isEnabled()
    assert tour.wait(tour.finished(w)) and w.drawing.program.strokes > 3
    assert tour.wait(lambda: w.shaded) and win.sheet.picture is w.shaded and win.sheet.drawing is None      # here the model itself
    win.go(1)
    assert win.sheet.drawing is w.drawing


@pytest.mark.parametrize("portrait", [False, True])
def test_turn_a_model(win, portrait):
    w = win.work
    w.set(portrait=portrait)
    win.image.tabs.options[2].click()
    assert not win.image.next.isEnabled() and "3D model" in win.sheet.drop[0]
    win.image.choices["model"].thumbs.options[1].click()
    assert tour.wait(tour.finished(w))
    for step in (0, 1):
        win.go(step)
        turn, g = w.turn, w.drawing.program

        def held():
            assert w.turn != turn and win.sheet.drawing is None and win.sheet.picture is w.shaded
            assert tour.wait(lambda: w.shaded.image.width < 400)            # quick pictures while it turns
            assert w.drawing.program is g and not w.busy
        pull(win, (100, 100), (140, 110), held)
        assert w.turn == pytest.approx((turn[0] + 7, turn[1], turn[2] + 28), abs=1.6) and all(v == round(v) for v in w.turn)
        assert win.sheet.drawing is None                                    # until its lines are there
        assert tour.wait(tour.finished(w)) and w.drawing.program is not g
        assert win.sheet.drawing is (w.drawing if step else None)
        assert tour.wait(lambda: w.shaded.image.width > 400)
    win.style_.options.click()
    c = win.style_.choices["model"]
    c.turns[2].rail.setValue(180)                                           # 0°
    assert w.turn[2] == 0
    c.straight.click()
    assert w.turn == w.model.turn


def test_styles_of_a_model(win):
    w = win.work
    win.image.tabs.options[2].click()
    win.image.choices["model"].thumbs.options[1].click()
    assert tour.wait(tour.finished(w))
    win.go(1)
    c, there = win.style_.choices["model"], lambda: {k for k, p in c.bound.items() if p.isVisible()}
    assert there() == {"layers", "pen"} and win.style_.head.text() == "Choose a style"
    c.bound["layers"].rail.setValue(6)
    c.through.click()
    assert there() == {"layers", "pen", "back"} and w.solid.layers == 10 and w.solid.see_through
    c.bound["back"].options[0].click()
    assert tour.wait(tour.finished(w)) and set(w.drawing.program.slot.tolist()) >= {0, 3}
    c.bound["pen"].options[0].click()                                       # the same pen for both
    assert tour.wait(tour.finished(w)) and 3 not in w.drawing.program.slot
    c.looks.options[2].click()
    assert there() == {"spacing", "lift", "pen"} and not c.through.isVisible()
    assert tour.wait(tour.finished(w)) and w.usable
    win.go(0)
    win.image.tabs.options[0].click()
    win.image.choices["picture"].thumbs.options[0].click()
    win.go(1)
    assert not c.looks.isVisible() and win.style_.choices["picture"].styles.isVisible()


def test_open_a_route_and_a_picture_as_its_terrain(win):
    w, c = win.work, win.image.choices["map"]
    Path("way.gpx").write_text(route_files()["way.gpx"], "utf8")
    win.open(str(Path("way.gpx").resolve()))
    assert w.source == "map" and w.title == "way" and win.image.tabs.at == 3
    assert "worked out from the heights" in words(win)
    assert tour.wait(tour.finished(w)) and win.sheet.drawing is w.drawing   # a map has nothing else to show
    g = w.drawing.program
    win.go(1)
    s = win.style_.choices["map"]
    assert s.bound["step"].value == w.step > 0 and not s.bound["tilt"].isVisible()
    s.views.options[1].click()
    s.bound["step"].rail.setValue(39)
    assert s.bound["tilt"].isVisible() and w.terrain.step == 40 and tour.wait(tour.finished(w)) and w.drawing.program is not g
    win.go(0)
    win.open(photo("hills.png"))                            # on this tab a picture is its terrain
    assert w.source == "map" and w.map.picture and len(w.map.route) and "bright is high" in words(win)
    Path("again.gpx").write_text(route_files()["way.gpx"], "utf8")
    win.open(str(Path("again.gpx").resolve()))
    assert w.map.picture and w.title == "again" and w.terrain.step == 0     # it stays with another route
    assert c.terrain.text() == "Leave out the picture"
    c.terrain.click()
    assert not w.map.picture and c.terrain.text() == "Use a picture for the hills…"
    c.thumbs.options[1].click()
    assert tour.wait(tour.finished(w)) and w.title == "Mountain" and w.step == 10


def test_a_map_from_a_picture_alone(win):
    w, c, s = win.work, win.image.choices["map"], win.style_.choices["map"]
    win.image.tabs.options[3].click()
    assert "route" in win.sheet.drop[0] and not win.image.next.isEnabled()
    win.open(photo("hills.png"))
    assert w.source == "map" and w.title == "hills" and tour.wait(tour.finished(w)) and w.usable
    win.go(1)
    assert s.bound["pen"].isVisible() and not s.bound["route_pen"].isVisible() and not win.style_.options.isVisible()
    win.go(0)
    c.terrain.click()
    assert w.map is None and not win.image.next.isEnabled()


def test_a_route_without_heights(win):
    from test_sources import GPX
    Path("flat.gpx").write_text(GPX.format("".join(f'<trkpt lat="46.{i}" lon="14.{i * i}"/>' for i in range(1, 9))), "utf8")
    win.open(str(Path("flat.gpx").resolve()))
    assert "no heights" in words(win) and tour.wait(tour.finished(win.work))
    win.go(1)
    s = win.style_.choices["map"]
    assert {k for k, p in s.bound.items() if p.isVisible()} == {"route_pen"} and not s.views.isVisible()


def test_shapes(win):
    w, c = win.work, win.image.choices["shapes"]
    win.image.tabs.options[4].click()
    assert len(w.shapes) == 1 and win.sheet.shapes == w.shapes and tour.wait(tour.finished(w)) and w.title == "shapes"     # something to begin with
    c.tiles[1].click()
    assert [s.kind for s in w.shapes] == ["square", "circle"] and w.shape.kind == "circle" and win.sheet.ring == 1 and c.pager.text == "Circle, 2 of 2"
    assert not c.bound["sides"].isVisible()
    c.bound["size"].rail.setValue(38)
    assert w.shape.size == 40 and w.shape.x == 210
    pull(win, (210, 128.5), (110, 70))
    assert (w.shape.x, w.shape.y) == pytest.approx((110, 90), abs=1) and not w.gripped
    assert (c.left.value(), c.front.value()) == (w.shape.x, 297 - w.shape.y)
    typed(c.left, "100")
    typed(c.front, "50")
    assert (w.shape.x, w.shape.y) == (100, 247)
    pull(win, (120, 247), (-500, 247))                      # its middle stays on the sheet
    assert w.shape.x == 0
    c.double.click()
    assert len(w.shapes) == 3 and (w.shape.x, w.shape.y) == (4, 251) and w.chosen == 2
    c.delete.click()
    assert len(w.shapes) == 2 and w.chosen == 1
    c.pager.back.click()
    assert w.shape.kind == "square" and win.sheet.ring == 0
    QTest.mouseClick(win.sheet, Qt.MouseButton.LeftButton, pos=on_sheet(win, 0, 267))
    assert w.shape.kind == "circle"
    assert tour.wait(tour.finished(w))
    c.delete.click()
    c.delete.click()
    assert w.shapes == [] and not win.image.next.isEnabled() and not c.delete.isVisible() and "Add a shape" in win.sheet.drop[1]
    c.tiles[3].click()
    assert c.bound["sides"].isVisible() and w.shape.kind == "polygon"


def test_colours_and_copies_of_shapes(win):
    w = win.work
    win.image.tabs.options[4].click()
    win.image.choices["shapes"].tiles[2].click()
    win.image.choices["shapes"].pager.back.click()
    win.image.choices["shapes"].delete.click()
    assert tour.wait(tour.finished(w))
    win.go(1)
    c, there = win.style_.choices["shapes"], lambda: {k for k, p in c.bound.items() if p.isVisible()}
    assert there() == {"pen", "width", "copies"} and c.bound["pen"].at == 3 and win.style_.head.text() == "Colour and copies"
    c.bound["copies"].rail.setValue(5)
    assert there() == {"pen", "width", "copies", "dx", "dy", "dturn", "dsize"} and w.shape.copies == 6
    rail, g = c.bound["dx"].rail, w.drawing.program
    QTest.mousePress(rail, Qt.MouseButton.LeftButton, pos=QPoint(rail.width() // 2 + 40, 12))
    assert w.gripped and win.sheet.drawing is None and w.shape.dx > 10      # the shapes themselves while the rail is held
    QTest.mouseRelease(rail, Qt.MouseButton.LeftButton, pos=QPoint(rail.width() // 2 + 40, 12))
    assert tour.wait(tour.finished(w)) and w.drawing.program is not g and win.sheet.drawing is w.drawing
    c.bound["pen"].options[0].click()
    assert w.shape.colour == (100, 0, 0, 0)
    win.style_.options.click()
    c.mix[1].rail.setValue(50)
    assert w.shape.colour == (100, 50, 0, 0)
    c.drift[1].rail.setValue(40)
    assert w.shape.dcolour == (0, 20, 0, 0)
    win.style_.back.click()
    assert c.bound["pen"].at == -1                                   # more than one pen
    assert tour.wait(tour.finished(w)) and {0, 1} <= set(w.drawing.program.slot.tolist())
    y = w.shape.dy
    c.bound["dy"].rail.setValue(c.bound["dy"].rail.maximum())
    assert w.shape.dy < y                                   # up on the sheet is less from its top


def test_shapes_go_along_to_other_paper(win):
    w = win.work
    win.image.tabs.options[4].click()
    win.image.size.options[2].click()                       # A5
    assert (w.shape.x, w.shape.y) == (105, 74) and w.shape.size == pytest.approx(59 * 148 / 297)
    w.reset()
    assert (w.shape.x, w.shape.y) == (210, 148.5) and w.shape.size == pytest.approx(59)


def test_shapes_are_kept(tmp_path):
    path = tmp_path / "settings.json"
    tour.start().close()
    w = Window(Work(path))
    w.show()
    w.image.tabs.options[4].click()
    w.image.choices["shapes"].tiles[1].click()
    assert tour.wait(lambda: len(Settings.load(path).shapes or []) == 2, 5)         # soon after the last change
    w.image.choices["shapes"].delete.click()
    w.close()
    assert Work(path).settings.shapes == w.work.shapes and len(w.work.shapes) == 1


def test_the_key_for_opening_asks_for_what_the_tab_shows(win, monkeypatch):
    asked = []
    monkeypatch.setattr(window.QFileDialog, "getOpenFileName", lambda parent, title, folder, kinds: asked.append((title, folder, kinds)) or ("", ""))
    for i in range(5):
        win.image.tabs.options[i].click()
        win._open_key()
    assert [a[0] for a in asked] == ["Open a picture", "Open a Word or text file", "Open a 3D model", "Open a route", "Open a picture"]
    assert all(a[1] for a in asked) and "*.stl" in asked[2][2] and "*.gpx" in asked[3][2]


# ----- plotting

def test_plot_pause_go_on_and_finish(win):
    g = drawn(win)
    m = win.plug.put_in(fast=2000)
    win.go(3)
    assert "Plotter found" in words(win) and win.plot.begin.isEnabled()
    win.plot.begin.click()
    assert tour.wait(lambda: win.work.job.state == "drawing") and win.plot.pause.isVisible()
    for i in range(3):                                      # the other steps are closed while it draws
        win.steps.steps[i].click()
    assert win.at == 3 and not any(s.isEnabled() for s in win.sheet.slots)
    win.open(photo("other.png"))                            # and no other drawing can take its place
    assert win.work.title == "photo"
    assert tour.wait(lambda: win.work.follow.t > g.seconds * .3)
    assert "%" in win.windowTitle()
    win.plot.pause.click()
    assert tour.wait(lambda: win.work.job.state == "paused") and "Paused" in words(win)
    n = len(m.lines)
    tour.wait(most=.1)
    assert len(m.lines) == n
    win.plot.resume.click()
    assert tour.wait(lambda: win.work.job.state == "done", 30)
    assert "Your drawing is finished" in words(win) and win.sheet.time is None and win.windowTitle() == "Drawing Robot"
    sent, own = m.lines[:], commands(g)
    assert [l for l in sent if l[:2] in ("G0", "G1", "G2", "G3")] == [l for l in own if l[:2] in ("G0", "G1", "G2", "G3")]
    win.plot.fresh.click()
    assert win.at == 0 and win.work.job is None


@pytest.mark.parametrize("stopped", [True, False])
def test_another_drawing_after_one_that_is_over(win, stopped):
    """The last step shows the new one, not the one that was plotted."""
    drawn(win)
    win.plug.put_in(fast=5000)
    win.go(3)
    win.plot.begin.click()
    assert tour.wait(lambda: win.work.job.state == "drawing" and win.work.follow.t > 5)
    if stopped:
        win.work.job.stop()
    assert tour.wait(lambda: not win.work.running, 30) and win.sheet.drawing is win.work.plotted
    before, held = win.work.drawing, win.work.held
    win.go(1)
    win.style_.choices["picture"].styles.options[3].click()
    assert tour.wait(tour.finished(win.work)) and win.work.drawing is not before
    win.go(3)
    assert win.sheet.drawing is win.work.drawing and "Get the plotter ready" in words(win) and win.plot.begin.isVisible()
    assert win.work.held == held and ("back in slot" in words(win)) == stopped        # the pen is still where it was


def test_stop_asks_first_and_says_which_pen_is_left(win):
    g = drawn(win)
    m = win.plug.put_in(fast=500)
    win.go(3)
    win.plot.begin.click()
    first = next(int(s) for s in g.slot if s >= 0)
    assert tour.wait(lambda: win.work.follow.program.position(win.work.follow.t)[3] == 1 and win.work.follow.t > 5)
    win.plot.stop.click()
    assert win.over and "M410" not in m.lines
    win.over.keep.click()
    assert win.work.running and win.over is None
    win.plot.stop.click()
    held = win.work.follow.program.position(win.work.follow.t)[2]
    win.over.yes.click()
    assert tour.wait(lambda: win.work.job.state == "stopped") and "M410" in m.lines
    assert tour.wait(lambda: win.work.held >= 0) and win.work.held in (first, held)
    pen = win.work.settings.rack().pens[win.work.held].name
    assert f"Put {pen} back in slot {win.work.held + 1}" in words(win) and win.plot.begin.isEnabled()


def test_plotter_missing(win):
    drawn(win)
    win.go(3)
    assert "No plotter on COM5" in words(win) and not win.plot.begin.isEnabled() and win.plot.again.isVisible()
    assert win.status.text() == "Not connected"
    win.plug.put_in()
    assert "Plotter found" in words(win) and win.plot.begin.isEnabled() and win.status.text() == "COM5 ready"


def test_plotter_on_another_port(win, monkeypatch):
    drawn(win)
    monkeypatch.setattr(usb.system, "ports", lambda: [("COM7", "USB serial", True)])
    monkeypatch.setattr(usb.system, "present", lambda name: name == "COM7")
    win.go(3)
    assert "It is on COM7 now." in words(win) and win.plot.again.text() == "Use COM7"
    win.plot.again.click()
    assert win.work.settings.port == "COM7" and "Plotter found" in words(win)


def test_cable_pulled_while_it_draws(win):
    g = drawn(win)
    win.plug.put_in(fast=300)
    win.go(3)
    win.plot.begin.click()
    assert tour.wait(lambda: win.work.follow and win.work.follow.t > g.seconds * .2)
    win.plug.marlin.close()
    os.unlink("COM5")
    assert tour.wait(lambda: win.work.job.state == "failed", 15)
    assert win.work.problem.title in words(win) and win.plot.again.isVisible() and not win.plot.begin.isEnabled()
    win.plug.marlin = None
    m = win.plug.put_in(fast=5000)
    win.plot.again.click()                                  # from the beginning
    assert tour.wait(lambda: win.work.job.state == "done", 30)
    assert [l for l in m.lines if l.startswith("G28")] == ["G28 Y", "G28 X"]


def test_closing_the_window_while_it_draws(win):
    g = drawn(win)
    m = win.plug.put_in(fast=300)
    win.go(3)
    win.plot.begin.click()
    assert tour.wait(lambda: win.work.follow and win.work.follow.t > g.seconds * .1)
    win.close()
    assert win.isVisible() and win.over
    win.over.keep.click()
    assert win.work.running
    win.close()
    win.over.yes.click()
    assert tour.wait(lambda: not win.isVisible(), 6) and "M410" in m.lines
    win.show()


def test_wifi(win):
    from test_link import Esp
    drawn(win)
    esp = Esp()
    try:
        win.work.set(link="wifi", host=esp.host)
        win.go(3)
        assert "Over Wi-Fi" in words(win) and win.plot.begin.isEnabled() and win.status.text() == "Over Wi-Fi"
        win.plot.begin.click()
        assert tour.wait(lambda: win.work.job.state == "drawing", 10)
        assert "so you can close this window" in words(win)
        win.close()                                         # it may close: the plotter draws by itself
        assert not win.isVisible() and not win.over
        win.show()
    finally:
        esp.close()


def test_wifi_without_a_plotter(win):
    drawn(win)
    win.work.set(link="wifi", host="127.0.0.1:9")
    win.go(3)
    assert "Get the plotter ready" in words(win) and win.plot.begin.isEnabled()     # it only asked whether one is drawing
    tour.wait(lambda: not win.work.looking, 10)
    win.plot.begin.click()
    assert tour.wait(lambda: win.work.job.state == "failed", 15)
    assert win.work.problem.title in words(win) and win.plot.choose.text() == "Change the address"


@pytest.mark.parametrize("same", [True, False])
def test_wifi_finds_the_plotter_drawing(win, same):
    """The window was closed while the plotter went on, and is opened again."""
    from test_link import Esp
    g = drawn(win)
    size = len(g.text()) + (0 if same else 9)
    esp = Esp(stream="processing", total701=size, processed=size // 2)
    try:
        win.work.set(link="wifi", host=esp.host)
        win.go(3)
        assert tour.wait(lambda: win.work.running, 10)
        assert "Plotting" in words(win) and win.plot.time.accessibleName().endswith(" %" if same else "is done")
        assert (win.sheet.time is not None) == same         # another drawing: where its pen is can't be known
        esp.ask(processed=size, stream="no stream")
        assert tour.wait(lambda: "finished" in words(win), 10) and win.work.job.state == "done"
    finally:
        esp.close()


def test_wifi_nobody_follows_twice(win, monkeypatch):
    """A new drawing is sent while the first question is still on its way."""
    from drawing_robot.link.wifi import WifiJob
    from test_link import Esp
    drawn(win)
    answer, real = threading.Event(), WifiJob._look

    def slow(job):
        if job._attach:
            answer.wait(5)
        return real(job)
    monkeypatch.setattr(WifiJob, "_look", slow)
    esp = Esp()
    try:
        win.work.set(link="wifi", host=esp.host)
        win.go(3)
        asked = win.work.job
        win.plot.begin.click()
        assert tour.wait(lambda: win.work.running and win.work.job.state == "drawing", 10)
        answer.set()                                        # now it says "drawing", but that is the new job
        asked.wait(3)
        assert not asked.alive and win.work.job is not asked and win.work.running
        assert not any("ABORT" in c for c in esp.commands())
    finally:
        esp.close()


# ----- settings and pens

def test_settings_are_kept(tmp_path):
    path = tmp_path / "some folder" / "settings.json"
    tour.start().close()
    w = Window(Work(path))
    w.show()
    w.settings(2)
    n = next(n for n in w.over.findChildren(Number) if n.accessibleName() == "Pen down")
    n.setFocus()
    n.selectAll()
    QTest.keyClicks(n, "42")
    QTest.keyClick(n, K.Key_Return)
    w.over.show_page(6)
    w.over.close_it()
    w.close()
    again = Work(path).settings
    assert again.pen_down == 42 and again.window


def test_pens(win):
    s = win.work.settings
    win.settings(1)
    v = win.over
    add = next(b for b in v.findChildren(controls.Key) if b.text() == "Add a pen")
    add.click()
    field = v.table.rows[-1][1][1].inner
    assert len(s.library) == 5 and field.hasFocus()
    QTest.keyClicks(field, "Ruby")
    QTest.keyClick(field, K.Key_Return)
    pen = s.library[-1]
    assert pen.name == "Ruby"
    kind = v.table.rows[-1][1][2]
    kind.setCurrentIndex(2)
    kind.activated.emit(2)
    assert pen.type != "fine" and v.table.rows[-1][1][5].accessibleName() == "Delete Ruby"
    v.table.rows[-1][1][0].click()                          # its colour
    panel = win.overs()[-1]
    panel._typed("cc2030")
    assert pen.color == "#cc2030"
    v.close_it()
    win._slot(2)
    win.over.list.options[-1].click()
    assert s.slots[2] == pen.id and win.over is None and win.sheet.slots[2].accessibleName() == "Slot 3, Ruby"
    win.settings(1)
    assert len(win.over.table.rows[-1][1]) == 5             # one in the rack can't be deleted
    assert len(win.over.table.rows[2][1]) == 6              # the one it took the place of can
    win.over.table.rows[2][1][5].click()
    assert [p.name for p in s.library] == ["Cyan", "Magenta", "Black", "Ruby"]


def test_from_one_field_of_a_pen_to_the_next(win):
    """What was changed is taken when the next field is clicked, and that one stays there to be typed in."""
    win.settings(1)
    s, rows = win.work.settings, win.over.table.rows
    name, wide, strong = (rows[1][1][i].inner for i in (1, 3, 4))
    name.setFocus()
    for field, text, after in ((name, "Pink", wide), (wide, ".7", strong), (strong, "60", name)):
        field.selectAll()
        QTest.keyClicks(field, text)
        QTest.mouseClick(after if after is name else after.lineEdit(), Qt.MouseButton.LeftButton)
        assert after.hasFocus()
    assert (s.library[1].name, s.library[1].width, s.library[1].strength) == ("Pink", .7, .6) and win.over.table.rows is rows
    assert (name.text(), wide.value(), wide.accessibleName()) == ("Pink", .7, "Width of Pink")
    kind = rows[1][1][2]
    kind.setCurrentIndex(2)
    kind.activated.emit(2)
    assert (wide.value(), strong.value()) == (1, 85)        # those of a marker


def test_swapping_two_pens_and_switching_one_off(win):
    s = win.work.settings
    a = list(s.slots)
    win._slot(0)
    win.over.list.options[1].click()
    assert s.slots == [a[1], a[0], a[2], a[3]]
    for i in range(3):
        win._slot(i)
        win.over.use.click()
        win.over.close_it()
    win._slot(3)
    assert s.on == [False, False, False, True] and not win.over.use.isEnabled()     # the last one stays


def test_reset_keeps_the_pens(win):
    win.work.settings.library[0].name = "Sky"
    win.work.set(pen_up=70, theme="dark")
    win.settings(6)
    win.over._reset()
    q = win.overs()[-1]
    q.yes.click()
    s = win.work.settings
    assert s.pen_up == Settings().pen_up and s.theme == "light" and s.library[0].name == "Sky" and win.over is None


def test_the_licences_can_be_read(win, monkeypatch, tmp_path):
    opened = []
    monkeypatch.setattr(settings_view.QDesktopServices, "openUrl", lambda url: opened.append(url.toLocalFile()))
    links = lambda: [k for k in win.over.pages[6].findChildren(controls.Link)]
    win.settings(6)
    assert not links()                                      # only the packed program has the file
    win.over.close_it()
    (tmp_path / "licences.txt").write_text("Qt")
    monkeypatch.setattr(settings_view, "ASSETS", tmp_path)
    win.settings(6)
    link, = links()
    link.click()
    assert opened == [str(tmp_path / "licences.txt")] and not flaws(win)
    assert any("LGPL" in t.text() for t in win.over.pages[6].findChildren(QLabel))      # says what it is made with


@pytest.mark.parametrize("there", [True, False])
def test_test_the_connection(win, there):
    if there:
        win.plug.put_in()
    win.settings(0)
    v = win.over
    v.test.click()
    assert not v.test.isEnabled()
    assert tour.wait(lambda: v.test.isEnabled(), 10)
    text = (v.answer.title.text() + v.answer.text.text()).replace("\u00a0", " ")
    assert ("The plotter answers on COM5." in text) if there else (v.answer.fault and len(text) > 20)


# ----- files and keys

def test_save_the_gcode(win, monkeypatch, tmp_path):
    g = drawn(win)
    out, asked = tmp_path / "š.gcode", []

    def ask(parent, title, start, kinds):
        asked.append(Path(start).name)
        return str(out), kinds
    monkeypatch.setattr(window.QFileDialog, "getSaveFileName", ask)
    win.go(3)
    win.plot.save.click()
    assert out.read_bytes() == g.text().encode() and asked == ["photo.gcode"] and win.plot.save.text() == "Saved"
    out = tmp_path / "no such folder" / "x.gcode"
    win.save()
    assert win.over and win.over.accessibleName() == "Couldn’t save the file"


def test_everything_can_be_reached_with_the_keyboard(win):
    drawn(win)
    win.plug.put_in()
    for i in range(4):
        win.go(i)
        win.player.play(False)
        QApplication.processEvents()
        want, got = set(win._around()), []
        for _ in range(len(want) + 3):
            QTest.keyClick(win.focusWidget(), K.Key_Tab)
            got.append(win.focusWidget())
        assert set(got) == want and len(want) > 8
        assert win.ring.isVisible()
        back = win.focusWidget()
        QTest.keyClick(back, K.Key_Backtab, Qt.KeyboardModifier.ShiftModifier)
        QTest.keyClick(win.focusWidget(), K.Key_Tab)
        assert win.focusWidget() is back
    win.settings(3)
    panel = win.over.panel
    for _ in range(12):
        QTest.keyClick(win.focusWidget(), K.Key_Tab)
        assert panel.isAncestorOf(win.focusWidget())        # it stays inside until it is closed
    QTest.keyClick(win.focusWidget(), K.Key_Escape)
    assert win.over is None


def test_through_all_steps_with_enter(win):
    drawn(win)
    win.plug.put_in()
    for i, page in enumerate(win.pages[:3]):
        assert win.at == i
        page.next.setFocus()
        QTest.keyClick(page.next, K.Key_Return)
    assert win.at == 3 and not win.plot.begin.hasFocus() and win.work.job is None    # one more Enter must not start the plotter
    QTest.keyClick(win.focusWidget(), K.Key_Return)
    assert win.work.job is None


def test_the_ring_is_cut_where_the_column_is(win):
    win.resize(880, 520)
    win.show()
    QApplication.processEvents()
    page = win.image
    QTest.keyClick(win, K.Key_Tab)
    target = page.fit.options[0]
    target.setFocus(Qt.FocusReason.TabFocusReason)
    page.scroll.verticalScrollBar().setValue(0)
    controls_bottom = page.scroll.geometry().bottom()
    QApplication.processEvents()
    assert not win.ring.isVisible() or win.ring.geometry().bottom() <= controls_bottom


def test_an_error_inside_is_shown_and_written_down(monkeypatch, tmp_path):
    from drawing_robot import app
    monkeypatch.setattr(app, "folder", lambda: tmp_path / "Drawing Robot")
    try:
        raise RuntimeError("nothing serious")
    except RuntimeError as e:
        path = app.note(type(e), e, e.__traceback__)
    assert "nothing serious" in path.read_text("utf8")


def test_no_thread_is_left_behind(win):
    drawn(win)
    names = [t for t in threading.enumerate() if not t.daemon]
    assert len(names) == 1
