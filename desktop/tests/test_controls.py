"""The parts of the window, each used with the mouse and with the keyboard."""
import pytest
import tour
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QAccessible, QColor, QInputMethodEvent, QInputMethodQueryEvent, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from drawing_robot.core.picture import ASSETS
from drawing_robot.core.settings import Settings
from drawing_robot.ui import theme
from drawing_robot.ui.controls import (Box, IconKey, Key, Line, Link, Number, Pager, PenDots, PlayKey, Rows, Segments, Select, Slider, Steps, Tabs,
                                       Thumbs, Tile, Toggle)

LEFT, K = Qt.MouseButton.LeftButton, Qt.Key


@pytest.fixture
def show():
    """Shows a part in a window of its own, with another one that can take the focus away."""
    app = QApplication.instance() or QApplication([])
    theme.start()
    theme.moves = False
    theme.use("light")
    made = []

    def put(part, width=None):
        w = QWidget()
        part.setParent(w)
        part.resize(width or part.sizeHint().width(), part.sizeHint().height())
        w.other = Link("other")
        w.other.setParent(w)
        w.other.move(0, 400)
        w.resize(700, 500)
        w.show()
        w.activateWindow()
        app.processEvents()
        made.append(w)
        return part
    yield put
    for w in made:
        w.close()


def said(signal):
    """Collects what a signal says."""
    got = []
    signal.connect(lambda *a: got.append(a[0] if a else None))
    return got


def name(w):
    return QAccessible.queryAccessibleInterface(w).text(QAccessible.Text.Name)


def wheel(w):
    at = QPointF(w.width() / 2, w.height() / 2)
    QApplication.sendEvent(w, QWheelEvent(at, w.mapToGlobal(at), QPoint(), QPoint(0, 120), Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
                                          Qt.ScrollPhase.NoScrollPhase, False))


@pytest.mark.parametrize("make, low, words", [
    (lambda: Key("Next: Style", "main"), 44, "Next: Style"), (lambda: Key("Add a pen", icon="plus"), 36, "Add a pen"),
    (lambda: Key("Stop", "fault", big=True), 44, "Stop"), (lambda: Link("More options"), 36, "More options"),
    (lambda: IconKey("plus", "Zoom in"), 36, "Zoom in"), (PlayKey, 44, "Play the preview"), (lambda: Tile("Circle", "circle", "Add a circle"), 44, "Add a circle")])
def test_buttons(show, make, low, words):
    b = show(make())
    got = said(b.clicked)
    QTest.mouseClick(b, LEFT)
    b.setFocus()
    for key in (K.Key_Space, K.Key_Return):
        QTest.keyClick(b, key)
    assert len(got) == 3
    b.setEnabled(False)
    QTest.mouseClick(b, LEFT)
    assert len(got) == 3
    assert b.height() >= low and b.width() >= 36
    assert name(b) == words
    b.grab()


def choices():
    look = ASSETS / "looks" / "line.png"
    from PySide6.QtGui import QPixmap
    dots = PenDots()
    dots.show_pens(Settings().rack().pens, [True] * 4, 0)
    return [Segments("Paper", ["A3", "A4", "A5", "A6"]), Segments("Way", ["Landscape", "Portrait"], icons=["landscape", "portrait"]),
            Tabs("What", [("Picture", "picture"), ("Text", "text"), ("Other", "usb")]), Rows("Style", [(n, "words", look) for n in ("One", "Two", "Three")]),
            Thumbs("Samples", [(str(i), QPixmap(str(look))) for i in range(8)]), dots]


@pytest.mark.parametrize("i", range(6))
def test_one_out_of_several(show, i):
    c = show((QApplication.instance() or QApplication([])) and choices()[i])
    got = said(c.changed)
    c.choose(0)
    assert got == []                                        # shown, not chosen by the user
    for o in c.options:
        assert o.width() >= 24 and o.height() >= 24 and name(o)
    QTest.mouseClick(c.options[1], LEFT)
    QTest.mouseClick(c.options[1], LEFT)
    assert got == [1] and c.options[1].isChecked()
    c.options[1].setFocus()
    QTest.keyClick(c.options[1], K.Key_Left)
    assert got == [1, 0] and c.options[0].hasFocus()
    QTest.keyClick(c.options[0], K.Key_Right)
    assert got == [1, 0, 1]
    QTest.keyClick(c.options[1], K.Key_Left)
    QTest.keyClick(c.options[0], K.Key_Left)                # at the end it stays where it is
    assert c.at == 0
    c.choose(0)
    assert [bool(o.focusPolicy() & Qt.FocusPolicy.TabFocus) for o in c.options] == [True] + [False] * (len(c.options) - 1)   # Tab stops once
    assert name(c)
    c.grab()


def test_pens_that_are_switched_off_are_not_offered(show):
    c = PenDots()
    c.show_pens(Settings().rack().pens, [True, False, True, True], 0)
    show(c)
    assert [o.isVisible() for o in c.options] == [True, False, True, True]
    assert [name(o) for o in c.options] == ["Cyan", "Magenta", "Yellow", "Black"]


def test_slider(show):
    s = show(Slider("Contrast", 0, 150, 10, lambda v: f"{v:.0f} %", 15))
    got = said(s.changed)
    s.set(100)
    assert got == [] and s.value == 100
    s.rail.setFocus()
    QTest.keyClick(s.rail, K.Key_Right)
    assert got == [110]
    QTest.mousePress(s.rail, LEFT, pos=QPoint(s.rail.width() - 2, 12))
    QTest.mouseRelease(s.rail, LEFT, pos=QPoint(s.rail.width() - 2, 12))
    assert got == [110, 150]
    x = round((s.rail.width() - 14) * 1.0) + 7              # take hold of the carriage and pull it half way
    QTest.mousePress(s.rail, LEFT, pos=QPoint(x, 12))
    QTest.mouseMove(s.rail, QPoint(s.rail.width() // 2, 12))
    QTest.mouseRelease(s.rail, LEFT, pos=QPoint(s.rail.width() // 2, 12))
    assert got[-1] == 80 or got[-1] == 70
    n = len(got)
    wheel(s.rail)
    assert len(got) == n                                    # the wheel scrolls the column
    assert name(s.rail) == "Contrast" and s.rail.accessibleDescription() == f"{s.value:.0f} %"
    assert s.rail.height() >= 24
    s.grab()


def test_a_slider_says_when_it_is_held(show):
    s = show(Slider("Turned", -45, 45, .5, lambda v: f"{v:g}°", 8))
    held, got = said(s.held), said(s.changed)
    middle = QPoint(s.rail.width() // 2, 12)
    s.set(0)
    QTest.mousePress(s.rail, LEFT, pos=middle)
    QTest.mouseMove(s.rail, middle + QPoint(30, 0))
    assert held == [True] and got and got[-1] > 5
    QTest.mouseRelease(s.rail, LEFT, pos=middle + QPoint(30, 0))
    s.rail.setFocus()
    QTest.keyClick(s.rail, K.Key_Left)
    assert held == [True, False]                            # the keyboard does not hold it


def test_a_slider_with_less_than_nothing_is_filled_from_its_middle(show):
    s, blue = show(Slider("Turned", -45, 45, .5, lambda v: f"{v:g}°")), theme.now.blue
    line = lambda: [x for x in range(s.width()) if s.grab().toImage().pixelColor(x, 24 + 12) == blue]
    s.set(0)
    assert line() == []
    s.set(30)
    assert min(line()) == pytest.approx(s.width() / 2, abs=8) and max(line()) > s.width() * .7
    s.set(-30)
    assert max(line()) == pytest.approx(s.width() / 2, abs=8) and min(line()) < s.width() * .3
    s.range(0, 90, 1, 0)
    s.set(45)
    assert min(line()) < 12


def test_pager(show):
    p = show(Pager("page"))
    got = said(p.changed)
    p.show_at(0, 3, "Page 1 of 3")
    assert not p.back.isEnabled() and name(p.back) == "Page before" and name(p.next) == "Next page" and p.accessibleName() == "Page 1 of 3"
    QTest.mouseClick(p.next, LEFT)
    assert got == [1]
    p.show_at(0, 1, "Page 1 of 1")
    assert not p.back.isVisible() and not p.next.isVisible()


def test_switch(show):
    s = show(Toggle("Edge lines", "Also draws faint edges"), 272)
    got = said(s.changed)
    s.set(True)
    assert got == [] and s.isChecked()
    QTest.mouseClick(s, LEFT, pos=QPoint(20, 10))           # its name works too
    s.setFocus()
    QTest.keyClick(s, K.Key_Space)
    QTest.keyClick(s, K.Key_Return)
    assert got == [False, True, False]
    assert name(s) == "Edge lines"
    s.grab()


def test_number(show):
    n = Number("Pen up", 0, 180, 5, "°")
    b = show(n.framed())
    got = said(n.changed)
    n.set(90)
    assert got == [] and n.text() == "90°"
    n.setFocus()
    n.selectAll()
    QTest.keyClicks(n, "55")
    assert got == []                                        # not before it is typed whole
    QTest.keyClick(n, K.Key_Return)
    assert got == [55]
    b.parentWidget().other.setFocus()
    assert got == [55]
    n.setFocus()
    QTest.keyClick(n, K.Key_Up)
    QTest.mouseClick(n.minus, LEFT)
    QTest.mouseClick(n.plus, LEFT)
    assert got == [55, 60, 55, 60]
    n.selectAll()
    QTest.keyClicks(n, "999")
    QTest.keyClick(n, K.Key_Return)
    assert 0 <= n.value() <= 180
    n.set(180)
    assert not n.plus.isEnabled() and n.minus.isEnabled()
    m = len(got)
    wheel(n)
    n.range(0, 100)
    assert len(got) == m and n.value() == 100 and not n.plus.isEnabled()
    assert name(n) == "Pen up" and name(n.minus) == "Pen up: less"
    b.grab()


def test_number_with_a_comma(show):
    """In Slovenia people type 0,4."""
    n = Number("Width", .1, 5, .05, "mm", 2, short=True)
    show(n.framed())
    got = said(n.changed)
    n.setFocus()
    n.selectAll()
    QTest.keyClicks(n, "0,65")
    QTest.keyClick(n, K.Key_Return)
    assert got == [.65] and n.text() == "0.65\u00a0mm"


def test_a_comma_from_a_phone(show):
    """The number keys of a phone may only have a comma. They write into the field instead of pressing keys."""
    n = show(Number("Pen width", .1, 5, .05, "mm", 2), 128)
    n.setFocus()
    n.selectAll()
    for c in "1,25":
        e = QInputMethodEvent()
        e.setCommitString(c)
        QApplication.sendEvent(n, e)
    n.interpretText()
    assert n.value() == 1.25


def test_the_enter_key_of_a_phone(show):
    """It ends the typing and closes the phone's keyboard. Qt would go on to the next part."""
    for part in Line("Address", "192.168.0.1"), Number("Pen width", .1, 5, .05, "mm", 2):
        show(part)
        ask = QInputMethodQueryEvent(Qt.InputMethodQuery.ImEnterKeyType | Qt.InputMethodQuery.ImCursorPosition)
        QApplication.sendEvent(part, ask)
        assert ask.value(Qt.InputMethodQuery.ImEnterKeyType) == Qt.EnterKeyType.EnterKeyDone.value
        assert isinstance(ask.value(Qt.InputMethodQuery.ImCursorPosition), int)


def test_line(show):
    l = Line("Address", "192.168.0.1")
    b = show(Box(l))
    got = said(l.changed)
    l.setFocus()
    l.selectAll()
    QTest.keyClicks(l, "10.0.0.7")
    QTest.keyClick(l, K.Key_Return)
    b.parentWidget().other.setFocus()
    assert got == ["10.0.0.7"]
    l.set("x")
    assert got == ["10.0.0.7"] and name(l) == "Address"
    b.grab()


def test_list(show):
    s = Select("Port")
    s.fill(["COM3", ("COM5", "COM5   USB serial"), "COM7"], 0)
    show(s)
    got = said(s.changed)
    s.setFocus()
    QTest.keyClick(s, K.Key_Down)
    assert got == [1]
    wheel(s)
    assert got == [1] and s.accessibleName() == "Port"
    s.showPopup()
    QTest.qWait(20)
    v = s.view()
    QTest.mouseClick(v.viewport(), LEFT, pos=v.visualRect(s.model().index(2, 0)).center())
    QTest.qWait(20)
    assert got == [1, 2] and s.currentIndex() == 2
    s.grab()


def test_steps(show):
    s = show(Steps())
    got = said(s.chosen)
    s.show_at(1, 2)
    for x in s.steps:
        QTest.mouseClick(x, LEFT)
    assert got == [0, 1, 2]
    assert [name(x) for x in s.steps] == ["Image", "Style", "Preview", "Plot"]
    assert s.steps[1].accessibleDescription() == "Step 2 of 4, you are here"
    s.grab()


def test_a_key_goes_down_under_the_mouse(show):
    theme.moves = True
    b = show(Key("Next", "main"))
    QTest.mousePress(b, LEFT)
    assert tour.wait(lambda: b.y0 == 4, 1)
    QTest.mouseRelease(b, LEFT)
    QApplication.sendEvent(b, QEvent(QEvent.Type.Leave))
    assert tour.wait(lambda: b.y0 <= 1, 1)
    theme.moves = False


@pytest.mark.parametrize("look", ["light", "dark"])
def test_everything_can_be_read(look):
    """Contrast after WCAG AA: 4.5 for text, 3 for the edges that show what can be clicked."""
    t = theme.THEMES[look]

    def light(c):
        f = [(v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4) for v in QColor(c).getRgbF()[:3]]
        return .2126 * f[0] + .7152 * f[1] + .0722 * f[2]

    def against(a, b):
        a, b = sorted((light(a), light(b)))
        return (b + .05) / (a + .05)
    for ground in (t.ground, t.surface):
        for colour in (t.ink, t.muted, t.fault):
            assert against(colour, ground) >= 4.5
        assert against(t.edge, ground) >= 3 and against(t.blue, ground) >= 3
    assert against(t.muted, t.recess) >= 4.5 and against(t.on_ink, t.ink) >= 4.5 and against(t.on_blue, t.blue) >= 4.5
