"""The program on a phone: fingers instead of a mouse, the phone's keyboard and its way back."""
from types import SimpleNamespace

import pytest
import tour
from PySide6.QtCore import QEvent, QObject, QPoint, Qt
from PySide6.QtGui import QGuiApplication, QInputMethodEvent, QTextCursor, QWindow
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from test_window import drawn, flaws, photo

from drawing_robot.ui import sources
from drawing_robot.ui.controls import Number

P = QPoint


def finger(w, part, a, b=None, steps=8, every=.008, rest=0, after=.03, reveal=True):
    """Puts a finger on a part of the window at a, moves it to b if there is one, and lifts it."""
    if reveal:
        w._reveal(part)
    b, at = b or a, part.mapTo(w, P(0, 0))                  # where it was: the part may scroll along
    assert part.visibleRegion().contains(a)
    QTest.touchEvent(w, w.device).press(0, at + a, w).commit()
    tour.wait(most=rest)
    for i in range(1, steps + 1) if b != a else ():
        QTest.touchEvent(w, w.device).move(0, at + a + (b - a) * i / steps, w).commit()
        tour.wait(most=every)
    QTest.touchEvent(w, w.device).release(0, at + b, w).commit()
    tour.wait(most=after)


def two(w, a, b, steps=6, last=0):
    """Two fingers on the sheet go from the places a to the places b. last: the one that stays longer."""
    at = w.sheet.mapTo(w, P(0, 0))
    go = lambda: QTest.touchEvent(w, w.device)
    go().press(0, at + a[0], w).commit()
    go().move(0, at + a[0], w).press(1, at + a[1], w).commit()
    for i in range(1, steps + 1):
        now = [at + p + (q - p) * i / steps for p, q in zip(a, b)]
        go().move(0, now[0], w).move(1, now[1], w).commit()
        tour.wait(most=.005)
    return lambda: (go().release(1 - last, at + b[1 - last], w).move(last, at + b[last], w).commit(), go().release(last, at + b[last], w).commit())


def mm_at(w, at):
    """What lies under this place of the sheet view, in mm on the bed."""
    s, f = w.sheet, w.sheet.frame
    m = f.width() / 420 * s.zoom
    return s.pan[0] + (at.x() - f.x()) / m, s.pan[1] + (at.y() - f.y()) / m


def test_flick_the_column(phone):
    w, bar = phone, phone.image.scroll.verticalScrollBar()
    finger(w, w.image.choices["picture"].thumbs.options[1], P(20, 20), P(20, -60))
    assert 40 < bar.value() and w.work.sample == -1         # it moved with the finger, and nothing under it was clicked
    at = bar.value()
    assert tour.wait(lambda: bar.value() > at + 10, 1)      # and glides on
    assert not w.image.choices["picture"].thumbs.options[1].isDown()


def test_tap(phone):
    w = phone
    finger(w, w.image.tabs.options[3], P(20, 20))
    assert w.work.source == "map"
    finger(w, w.image.tabs.options[0], P(20, 20))
    finger(w, w.image.choices["picture"].thumbs.options[0], P(20, 20))
    assert w.work.source == "picture" and w.work.sample == 0
    finger(w, w.image.fit.options[1], P(20, 12), P(24, 15))                 # a finger slips a little
    assert w.work.style.fit


def test_swipe_right_after_a_tap(phone):
    """Qt would take the two for a double click and not scroll."""
    w, bar = phone, phone.image.scroll.verticalScrollBar()
    finger(w, w.image.tabs.options[2], P(20, 20), after=0)
    finger(w, w.image.tabs.options[2], P(20, 30), P(20, -40))
    assert bar.value() > 30


def test_a_hidden_column_stops_gliding(phone):
    """Until it has, Qt lets the next one follow the finger, but not glide on."""
    w = phone
    drawn(w)
    finger(w, w.image.tabs, P(20, 40), P(20, -30), after=0)
    w.go(1)
    bar = w.style_.scroll.verticalScrollBar()
    finger(w, w.style_.choices["picture"].styles, P(200, 60), P(200, -10), after=0)
    at = bar.value()
    assert at > 30 and tour.wait(lambda: bar.value() > at + 20, 1)


def test_a_slider_only_moves_sideways(phone):
    w = phone
    drawn(w)
    w.go(1)
    w.style_.options.click()
    tour.wait(most=.02)
    s, bar = w.style_.choices["picture"].bound["contrast"], w.style_.scroll.verticalScrollBar()
    assert s.value == 1 and bar.maximum() > 40
    for rest in (0, .2):                                    # the column scrolls, also if the finger rested on the slider first
        bar.setValue(0)
        finger(w, s.rail, P(150, 12), P(150, -40), rest=rest)
        assert s.value == 1 and bar.value() > 15 and not s.rail.isSliderDown()
        tour.wait(most=.5)
    finger(w, s.rail, P(200, 12), P(120, 16), every=.03)
    assert s.value == pytest.approx(.6, abs=.11)            # 80 of 298 px: it goes as far as the finger, from where it was
    at = s.value
    finger(w, s.rail, P(60, 12), P(140, 14), steps=2, every=0)
    assert s.value == pytest.approx(at + .4, abs=.11)       # so quick that Qt tells of it only afterwards
    finger(w, s.rail, P(7, 12))
    assert s.value == 0                                     # a tap: it comes to the finger


def test_two_fingers_on_the_sheet(phone):
    w, s = phone, phone.sheet
    drawn(w)
    c = s.frame.toRect().center() + P(20, 10)
    assert not w.whole.isVisible()
    middle = mm_at(w, c)
    lift = two(w, (c - P(20, 0), c + P(20, 0)), (c - P(60, 10), c + P(60, 10)))
    assert s.zoom == pytest.approx(3.04, abs=.05) and mm_at(w, c) == pytest.approx(middle, abs=1)
    lift()
    assert w.whole.isVisible() and s.zoom > 3               # what was between the fingers stayed there
    pan = s.pan
    finger(w, s, c, c + P(48, 0))
    assert s.pan[0] == pytest.approx(pan[0] - 40 * 420 / s.frame.width() / s.zoom, abs=2) and s.pan[1] == pan[1]      # 8 px are for a tap that slips
    two(w, (c - P(60, 0), c + P(60, 0)), (c - P(5, 0), c + P(5, 0)))()
    assert s.zoom == 1 and s.pan == (0, 0) and not w.whole.isVisible()
    two(w, (c - P(20, 0), c + P(20, 0)), (c - P(40, 0), c + P(40, 0)))()
    w.whole.click()
    assert s.zoom == 1


def test_double_tap(phone):
    w, s = phone, phone.sheet
    drawn(w)
    c = s.frame.toRect().center()
    finger(w, s, c)
    tour.wait(most=.36)
    finger(w, s, c)                                         # two single ones
    assert s.zoom == 1
    finger(w, s, c + P(3, 2))
    assert s.zoom == 3
    finger(w, s, c)                                         # the third is the first of the next two
    assert s.zoom == 3
    finger(w, s, c)
    assert s.zoom == 1


def test_tap_the_empty_sheet(phone):
    w, asked = phone, []
    w.image.ask_file.disconnect()
    w.image.ask_file.connect(lambda title, kinds: asked.append(title))
    c = w.sheet.frame.toRect().center()
    assert w.sheet.drop[0] == "Tap to open a picture"
    finger(w, w.sheet, c)
    finger(w, w.sheet, c, c + P(40, 0))                     # no tap
    w.image.tabs.options[3].click()
    tour.wait(most=.4)
    finger(w, w.sheet, c)
    assert asked == ["Open a picture", "Open a route"]
    drawn(w)
    tour.wait(most=.4)
    finger(w, w.sheet, c)
    assert len(asked) == 2


def test_tap_a_slot(phone):
    w = phone
    finger(w, w.sheet.slots[2], P(20, 12))
    assert w.over.accessibleName() == "Slot 3" and not flaws(w)


def test_drag_a_shape_and_a_model(phone):
    w, s = phone, phone.sheet
    w.image.tabs.options[4].click()
    assert tour.wait(tour.finished(w.work))
    old = w.work.shape
    x0, m, y0, _ = s.scale()
    c = s.frame.topLeft().toPoint() + P(round(old.x * m), round(old.y * m))
    finger(w, s, c + P(3, 3), c + P(43, 3))
    assert w.work.shape.x == pytest.approx(old.x + 32 / m, abs=4) and w.work.shape.y == pytest.approx(old.y, abs=1)
    w.image.tabs.options[2].click()
    w.image.choices["model"].thumbs.options[1].click()
    turn = w.work.turn
    finger(w, s, c, c + P(48, 0))
    assert w.work.turn[2] > turn[2] + 20 and w.work.turn[0] == turn[0] and not s._moved


def keyboard(w, high):
    """The phone's keyboard opens or closes, and the phone makes the window shorter."""
    w.show_keyboard(high > 0)
    w.resize(360, 640 - high)


def test_the_keyboard(phone):
    w = phone
    w.image.tabs.options[1].click()
    field, before = w.image.choices["text"].typing, w.image.scroll.geometry()
    field.setPlainText("\n".join(f"Line {i}" for i in range(40)))
    tour.wait(most=.05)
    assert not field.verticalScrollBar().isVisible() and field.height() > 40 * 15 and w.image.scroll.verticalScrollBar().maximum() > 500
    w.image.scroll.verticalScrollBar().setValue(300)
    at = field.viewport().mapFrom(w, before.center())
    finger(w, field.viewport(), at, reveal=False)
    assert QApplication.focusWidget() is field
    told = lambda: QApplication.inputMethod().inputItemTransform().map(P(0, 0)) == field.mapTo(w, P(0, 0))
    assert told()                                           # Android looks there for a finger that wants to copy or paste
    keyboard(w, 260)
    seen = w.image.scroll.geometry()
    assert not w.sheet.isVisible() and not w.image.next.isVisible() and seen.top() < before.top() and seen.bottom() == 640 - 260 - 1
    cursor = lambda: field.viewport().mapTo(w, field.cursorRect().center()).y()
    assert seen.top() < cursor() < seen.bottom() and told()
    QTest.keyClick(field, Qt.Key.Key_End, Qt.KeyboardModifier.ControlModifier)
    QTest.keyClicks(field, " and one more")
    tour.wait(most=.02)
    assert seen.top() < cursor() < seen.bottom() and told()                 # it follows what is typed
    keyboard(w, 0)
    assert w.sheet.isVisible() and w.image.next.isVisible() and w.image.scroll.geometry() == before
    assert w.image.scroll.verticalScrollBar().value() == 300


def test_a_second_keyboard(phone, monkeypatch):
    """The phone's own keyboard keeps the word that is being typed to itself until it is finished. Keys from another one come after it."""
    phone.image.tabs.options[1].click()
    field = phone.image.choices["text"].typing

    def commit():
        done = QInputMethodEvent()
        done.setCommitString("plo")
        QApplication.sendEvent(field, done)
    monkeypatch.setattr(sources, "QApplication", SimpleNamespace(inputMethod=lambda: SimpleNamespace(commit=commit)), raising=False)
    field.setPlainText("Hello ")
    field.moveCursor(QTextCursor.MoveOperation.End)
    QApplication.sendEvent(field, QInputMethodEvent("plo", []))
    QTest.keyClick(field, Qt.Key.Key_T)
    assert field.toPlainText() == "Hello plot"


def test_the_keyboard_in_the_settings(phone):
    w = phone
    w.settings(3)
    field = w.over.pages[3].findChildren(type(w.over.pages[3].parts[0][0].control.inner))[-1]
    field.setFocus()
    keyboard(w, 300)
    at = field.mapTo(w, field.rect().center()).y()
    assert 0 < at < 340 and w.over.scrolls[3].geometry().bottom() < 340
    keyboard(w, 0)
    assert w.over.scrolls[3].geometry().bottom() == 639


def on_keyboard(text):
    """Keys of the phone's own keyboard. Android puts the cursor behind each one, also if the field didn't take it."""
    for k in text:
        field, what = QApplication.focusObject(), Qt.InputMethodQuery
        at = min(field.inputMethodQuery(what.ImCursorPosition), field.inputMethodQuery(what.ImAnchorPosition)) + 1
        key = QInputMethodEvent()
        key.setCommitString(k)
        for e in key, QInputMethodEvent("", [QInputMethodEvent.Attribute(QInputMethodEvent.AttributeType.Selection, at, 0)]):
            QApplication.sendEvent(field, e)


def test_a_number_and_a_list(phone):
    """What is typed takes the place of the number that was tapped. The longest words and numbers fit, and a list has room for a finger."""
    w, pen = phone, phone.work.settings.library[0]
    pen.type, pen.width, pen.strength = "cpencil", 2.55, 1
    w.settings(1)
    kind, wide = w.over.table.rows[0][1][2], w.over.table.rows[0][1][3].inner
    assert not flaws(w)
    finger(w, wide, wide.rect().center())
    on_keyboard("0,,65")
    finger(w, kind, kind.rect().center())
    assert pen.width == .65 and not flaws(w)
    assert kind.view().isVisible() and kind.view().visualRect(kind.model().index(1, 0)).height() >= 44
    opened = []
    kind.opens.connect(lambda: opened.append(1))
    w.resize(360, 600)                                      # the keyboard went away only now: the list may have been squeezed
    tour.wait(most=.02)
    assert opened and kind.view().isVisible()
    kind.hidePopup()
    finger(w, kind, kind.rect().center(), kind.rect().center() - P(0, 90), rest=.2)
    assert not kind.view().isVisible()                      # it was a swipe


def test_closing_the_settings_while_typing(phone):
    w = phone
    w.focusWidget().clearFocus()                            # as after the start: nothing to go back to
    w.settings(5)
    field = w.over.pages[5].findChild(Number)
    finger(w, field, field.rect().center())
    keyboard(w, 300)
    finger(w, w.over.shut, w.over.shut.rect().center(), reveal=False)
    keyboard(w, 0)
    assert not w.over and not w.ring.isVisible()


def test_the_way_back(phone):
    w, back = phone, lambda: QTest.keyClick(w.focusWidget() or w, Qt.Key.Key_Back)
    drawn(w)
    w.go(1)
    w.style_.options.click()
    w.settings(-1)
    assert w.over.nav.isVisible() and not any(s.isVisible() for s in w.over.scrolls) and not flaws(w)
    w.over.nav.options[4].click()
    assert w.over.panel.title == "Speed" and not w.over.nav.isVisible()
    back()
    assert w.over.nav.isVisible() and w.over.panel.title == ""
    w.over.nav.options[4].click()                           # the same page again
    assert w.over.scrolls[4].isVisible()
    w.over.up.click()
    back()
    assert w.over is None and w.style_.more
    back()
    assert w.at == 1 and not w.style_.more
    w.go(3)
    for at in (2, 1, 0):
        back()
        assert w.at == at
    w.open(photo("another.png"))
    assert w.at == 0


def test_the_way_back_and_a_list(phone):
    w, back = phone, lambda: QTest.keyClick(w.windowHandle(), Qt.Key.Key_Back)
    w.settings(1)
    kind = w.over.table.rows[0][1][2]
    finger(w, kind, kind.rect().center())
    assert kind.view().isVisible()
    back()
    assert not kind.view().isVisible() and w.over.panel.title == "Pens"     # only the list closes
    # Android tells Qt a little late that a finger was on the list: its window gets the keys then, although it has closed
    other = QWindow()
    other.show()
    other.requestActivate()
    tour.wait(most=.02)
    assert QGuiApplication.focusWindow() is other           # as when the phone's list of files is open
    QApplication.instance().focusWindowChanged.emit(kind.view().window().windowHandle())
    tour.wait(most=.02)
    assert QGuiApplication.focusWindow() is w.windowHandle()


class HandOn(QObject):
    """Python can't make the events that tell a window that it loses or gets what it is painted on. So another window loses it."""
    def __init__(self, to):
        super().__init__()
        self.to, self.other = to, QWindow()
        self.other.installEventFilter(self)

    def eventFilter(self, _, e):
        if e.type() == QEvent.Type.PlatformSurface:
            QApplication.sendEvent(self.to, e)
        return False


def test_back_from_another_app(phone):
    """The phone takes away what an app paints on while it is not seen. What changed meanwhile must show when it is back."""
    w, screen = phone, HandOn(phone.windowHandle())
    screen.other.create()
    drawn(w)
    w.go(2)
    w.player.play(False)
    shown = lambda: (tour.wait(most=.05), w.screen().grabWindow(w.winId()).toImage())[1]
    before, (pens, _) = shown(), w.work.order()
    assert before == w.grab().toImage()
    screen.other.destroy()
    w.preview.order.show_pens(pens, len(pens) - 1)
    screen.other.create()
    assert before != shown() == w.grab().toImage()
    w.settings(4)
    fields = w.over.pages[4].findChildren(Number)
    finger(w, fields[0], fields[0].rect().center())
    assert w.isActiveWindow() and w.ring.isVisible()        # it still knows that it has the keyboard, and takes what is typed
    fields[0].selectAll()
    QTest.keyClicks(fields[0], "55")
    finger(w, fields[1], fields[1].rect().center())
    assert w.work.settings.draw_speed == 55


def test_the_speeds_are_in_sight(phone):
    """Beside the player's rail where it stays long enough, otherwise at the top of the column; also after a phone or a tablet is turned."""
    w = phone
    drawn(w)
    w.go(2)
    for size in ((360, 740), (740, 360), (1200, 800), (800, 1200), (840, 700), (320, 640)):
        w.resize(*size)
        tour.wait(most=.03)
        there = [s for s in (w.player.speed, w.preview.speed) if s.isVisible()]
        assert len(there) == 1 and there[0].visibleRegion().boundingRect() == there[0].rect(), size
        assert w.player.rail.width() > 110, size


def test_nothing_stays_lit_under_a_finger(phone):
    from drawing_robot.ui.controls import hovered
    w = phone
    finger(w, w.tune, P(10, 10))
    assert w.over.nav.isVisible()
    w.over.close_it()
    assert not hovered(w.tune)
