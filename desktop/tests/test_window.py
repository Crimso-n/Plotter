"""The whole program: the real window with a pretend plotter."""
import os
import threading
from pathlib import Path

import pytest
import tour
from PIL import Image, ImageDraw
from PySide6.QtCore import QMimeData, QPoint, QPointF, QRect, Qt, QUrl
from PySide6.QtGui import QAccessible, QDropEvent, QFontMetrics, QFontMetricsF
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QAbstractButton, QApplication, QComboBox, QLabel, QLineEdit, QScrollArea, QSlider

from drawing_robot.core.settings import Settings
from drawing_robot.link import usb
from drawing_robot.ui import controls, settings_view, sheet_view, steps, theme, window
from drawing_robot.ui.controls import Number, focusable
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


@pytest.mark.parametrize("size", [(880, 520), (1100, 700), (1280, 800), (1920, 1040)])
def test_every_screen_at_every_size(size):
    w, found, stops = tour.start(size=size), {}, []

    def look(name):
        stops.append(name)
        if bad := flaws(w):
            found[name] = bad
        if size[0] == 1100:                                 # dark is only colours, once is enough
            theme.use("dark")
            assert not w.grab().isNull()
            theme.use("light")
    tour.tour(w, look, detail=60)
    w.close()
    assert found == {} and len(stops) == 24


# ----- pictures

def test_open_a_picture_with_special_letters(win):
    g = drawn(win, photo("š č ž.png"))
    assert win.at == 0 and win.work.title == "š č ž" and g.strokes > 10
    win.go(1)
    mode = win.work.style.mode
    QTest.mouseClick(win.style_.styles.options[3], Qt.MouseButton.LeftButton)
    assert win.work.style.mode == "pixel" != mode and win.work.busy
    assert tour.wait(tour.finished(win.work)) and win.work.drawing.program is not g
    assert win.style_.next.isEnabled()


@pytest.mark.parametrize("name, data", [("not a picture.png", b"hello"), ("empty.jpg", b""), ("old.doc", b"\xd0\xcf\x11\xe0"), ("nothing.txt", b""),
                                        ("broken.docx", b"PK\x03\x04nonsense")])
def test_a_file_that_cannot_be_opened_is_explained(win, name, data):
    g = drawn(win)
    Path(name).write_bytes(data)
    win.open(str(Path(name).resolve()))
    tour.wait(most=.02)
    assert win.image.alert.isVisible() and len(win.image.alert.text.text()) > 15
    assert win.work.drawing.program is g                    # what was there stays
    win.image.thumbs.options[0].click()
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
    for change in (lambda: win.style_.colours.options[1].click(), lambda: win.style_.detail.rail.setValue(5), lambda: win.style_.options.click(),
                   lambda: win.style_.contrast.rail.setValue(4)):
        old = win.work.drawing.program
        change()
        assert tour.wait(tour.finished(win.work))
        assert win.work.drawing.program is not old or change is not None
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
    assert tour.wait(lambda: p.t > g.seconds * .01, 5) and win.sheet.time == p.t
    QTest.keyClick(win, K.Key_Space)
    assert not p.playing
    t = p.t
    tour.wait(most=.1)
    assert p.t == t
    p.speed.options[3].click()                              # 25×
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


def test_text_with_several_pages(win):
    win.image.tabs.options[1].click()
    assert not win.image.next.isEnabled()
    win.image.typing.setPlainText("\n".join(f"Line {i} of a long letter" for i in range(60)))
    assert tour.wait(tour.finished(win.work)) and win.work.pages > 1
    win.go(1)
    assert win.style_.pager.isVisible()
    first = win.work.drawing.program
    win.style_.pager.next.click()
    assert tour.wait(tour.finished(win.work)) and win.work.page == 1 and win.work.drawing.program is not first
    win.go(0)
    win.image.typing.setPlainText("Short")
    assert tour.wait(lambda: win.work.text == "Short" and tour.finished(win.work)()) and win.work.pages == 1 and win.work.page == 0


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
    monkeypatch.setattr(usb, "ports", lambda: [("COM7", "USB serial", True)])
    monkeypatch.setattr(usb, "present", lambda name: name == "COM7")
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
        assert tour.wait(lambda: win.work.job.state == "done", 10) and "finished" in words(win)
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
