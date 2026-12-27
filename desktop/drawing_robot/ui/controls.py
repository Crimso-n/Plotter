"""The parts of the window: keys, choices, rails, switches, fields.

Each is one of Qt's own controls with our own look, so the keyboard and screen readers work as everywhere in Windows. Text sizes and
measures are those of the approved screens. A part may paint a little past its place (`bleed`: left, top, right, bottom), for example
the blue frame around a chosen picture; Stack makes room for that.
"""
import re

from PySide6.QtCore import QEasingCurve, QEvent, QLocale, QPointF, QRectF, QSize, QSizeF, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QFontMetricsF, QPalette, QPen, QPixmap
from PySide6.QtWidgets import (QAbstractButton, QAbstractSpinBox, QButtonGroup, QCheckBox, QComboBox, QDoubleSpinBox, QLabel, QLineEdit,
                               QListView, QProgressBar, QPushButton, QRadioButton, QScrollArea, QScroller, QScrollerProperties, QSizePolicy, QSlider,
                               QStyledItemDelegate, QWidget)

from . import theme
from .theme import box, dot, font, icon, painting, write

PRESS = 80                                  # ms for a key to go down
SLIP = 8                                    # px that a finger may slip in a tap
NONE = (0, 0, 0, 0)


def glue(text):
    """Keep a number and its unit on one line."""
    return re.sub(r"(\d) (?=(?:mm/s²|mm/s|mm|m|min|h|ms|px|kB|MB)\b|%)", "\\1\u00a0", text)


def hovered(widget):
    """Whether the mouse is on it. Where a finger touched last nothing stays lit."""
    return widget.underMouse() and not theme.touch


class Glide:
    """A number that moves to its new value and repaints its widget on the way."""

    def __init__(self, widget, value):
        self.value = self.goal = value
        self._widget = widget
        self._run = QVariantAnimation(widget)
        self._run.setDuration(PRESS)
        self._run.setEasingCurve(QEasingCurve.Type.OutQuad)
        self._run.valueChanged.connect(self._set)

    def _set(self, v):
        self.value = v
        self._widget.update()

    def to(self, goal):
        if goal == self.goal:
            return
        self.goal = goal
        self._run.stop()
        if theme.moves and self._widget.isVisible():
            self._run.setStartValue(float(self.value))
            self._run.setEndValue(float(goal))
            self._run.start()
        else:
            self._set(goal)


class Button(QPushButton):
    """What every push button shares: Enter works too, and it repaints when the mouse comes and goes."""
    bleed = NONE

    def __init__(self, text, parent=None):
        super().__init__(text, parent)
        self.setAutoDefault(True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def wide(self, size=15, weight=500):
        return QFontMetricsF(font(size, weight)).horizontalAdvance(self.text())

    def minimumSizeHint(self):
        return self.sizeHint()


class Pressed(Button):
    """A button that goes 3 px down when pressed, and up a little under the mouse. One that cannot act lies flat."""
    bleed = (0, 1, 0, 0)

    def __init__(self, text):
        super().__init__(text)
        self._lift = Glide(self, 0)
        self.pressed.connect(self._settle)
        self.released.connect(self._settle)

    def _settle(self):
        self._lift.to(3 if self.isDown() else -1 if hovered(self) and self.isEnabled() else 0)

    def event(self, e):
        if e.type() in (QEvent.Type.HoverEnter, QEvent.Type.HoverLeave, QEvent.Type.EnabledChange):
            self._settle()
        return super().event(e)

    @property
    def y0(self):
        return 1 + (self._lift.value if self.isEnabled() else 3)


class Key(Pressed):
    """main: filled with ink, one per screen. fault: for what cannot be undone. One that cannot act yet is grey."""

    def __init__(self, text, kind="plain", icon=None, big=False):
        super().__init__(text)
        self.kind, self.icon, self.tall = kind, icon, 44 if big or kind == "main" else 36

    def sizeHint(self):
        return QSize(round(self.wide()) + 34 + (28 if self.icon else 0), self.tall + 4)

    def paintEvent(self, _):
        t, w, h, y, off = theme.now, self.width(), self.tall, self.y0, not self.isEnabled()
        line = t.fault if self.kind == "fault" else t.edge
        colour = t.muted if off else {"main": t.on_ink, "fault": t.fault, "plain": t.ink}[self.kind]
        with painting(self) as p:
            if off:
                box(p, 0, y, w, h, t.recess)
            else:
                box(p, 0, 4, w, h, t.blue if self.kind == "main" else line)
                box(p, 0, y, w, h, t.ink if self.kind == "main" else t.surface, line=None if self.kind == "main" else line)
            text = min(self.wide(), w - 16 - (28 if self.icon else 0))
            x = (w - text - (28 if self.icon else 0)) / 2
            if self.icon:
                icon(p, self.icon, x, y + (h - 20) / 2, colour)
                x += 28
            write(p, self.text(), x, y, text + 1, h, colour)


class Tile(Pressed):
    """A key with an icon over its name."""

    def __init__(self, text, icon, says):
        super().__init__(text)
        self.icon = icon
        self.setAccessibleName(says)

    def sizeHint(self):
        return QSize(62, 60)

    def paintEvent(self, _):
        t, w, y = theme.now, self.width(), self.y0
        with painting(self) as p:
            box(p, 0, 4, w, 56, t.edge)
            box(p, 0, y, w, 56, t.surface, line=t.edge)
            icon(p, self.icon, (w - 24) / 2, y + 7, t.ink, 24, 1.6)
            write(p, self.text(), 2, y + 33, w - 4, 18, t.ink, 13, 500, "centre")


class Link(Button):
    """A quiet button: words, underlined unless there is an icon that says enough."""

    def __init__(self, text, icon=None, line=True, colour="ink"):
        super().__init__(text)
        self.icon, self.line, self.colour = icon, line, colour
        if line:
            self.setCursor(Qt.CursorShape.PointingHandCursor)

    def sizeHint(self):
        return QSize(round(self.wide()) + 1 + (28 if self.icon else 0), 36)

    def paintEvent(self, _):
        t, x = theme.now, 28 if self.icon else 0
        colour = getattr(t, self.colour) if self.isEnabled() else t.muted
        with painting(self) as p:
            if self.icon:
                icon(p, self.icon, 0, 8, colour)
            write(p, self.text(), x, 0, self.width() - x, 36, colour)
            over = hovered(self) and self.isEnabled()
            if self.line or over:
                p.setPen(QPen(t.ink if over and self.line else t.edge, 1))
                p.drawLine(x, 28.5, x + min(self.wide(), self.width() - x), 28.5)


class IconKey(Button):
    """A small button with only an icon; the name is shown as a tip and read aloud."""

    def __init__(self, icon, name):
        super().__init__("")
        self.icon = icon
        self.call(name)

    def call(self, name):
        self.setAccessibleName(name)
        self.setToolTip(name)

    def sizeHint(self):
        return QSize(36, 36)

    def paintEvent(self, _):
        t = theme.now
        with painting(self) as p:
            if self.isEnabled() and (hovered(self) or self.isDown()):
                box(p, 0, 0, 36, 36, t.recess)
            icon(p, self.icon, 8, 8, t.ink if self.isEnabled() else t.edge)


class PlayKey(Pressed):
    """The round key of the player."""

    def __init__(self):
        super().__init__("")
        self.show_playing(False)

    def show_playing(self, on):
        self.on = on
        name = "Pause the preview" if on else "Play the preview"
        self.setAccessibleName(name)
        self.setToolTip(name)
        self.update()

    def sizeHint(self):
        return QSize(44, 48)

    def paintEvent(self, _):
        t, y = theme.now, self.y0
        with painting(self) as p:
            if self.isEnabled():
                box(p, 0, 4, 44, 44, t.blue, 22)
            box(p, 0, y, 44, 44, t.ink if self.isEnabled() else t.recess, 22)
            icon(p, "pause" if self.on else "play", 12, y + 12, t.on_ink if self.isEnabled() else t.muted)


# ---------- one out of several

class Choices(QWidget):
    """Buttons of which one is chosen. Tab goes to the chosen one, the arrow keys to the others. changed: the user chose another."""
    bleed = NONE
    changed = Signal(int)

    def __init__(self, name):
        super().__init__()
        self.setAccessibleName(name)
        self.group = QButtonGroup(self)
        self.options = []
        self.at = -1
        self.group.idClicked.connect(self._clicked)

    def put(self, option):
        option.setParent(self)
        self.group.addButton(option, len(self.options))
        self.options.append(option)
        return option

    def _clicked(self, i):
        if i != self.at:
            self.at = i
            self.changed.emit(i)

    def choose(self, i):
        """Show this one as chosen (-1: none), without a signal."""
        self.at = i
        self.group.setExclusive(False)
        for k, o in enumerate(self.options):
            o.setChecked(k == i)
            o.setFocusPolicy(Qt.FocusPolicy.StrongFocus if k == max(0, i) else Qt.FocusPolicy.ClickFocus)
        self.group.setExclusive(True)


class Pick(QRadioButton):
    """One of several, anywhere on it can be clicked."""

    def __init__(self, text):
        super().__init__(text)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)

    def hitButton(self, at):
        return self.rect().contains(at)

    def keyPressEvent(self, e):
        way = {Qt.Key.Key_Left: -1, Qt.Key.Key_Up: -1, Qt.Key.Key_Right: 1, Qt.Key.Key_Down: 1}.get(e.key())
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.click()
        else:
            super().keyPressEvent(e)
            if way and self.hasFocus():                     # Qt found none on that side: to the one before or after
                others = [o for o in self.parentWidget().options if not o.isHidden()]
                i = others.index(self) + way
                if 0 <= i < len(others):
                    others[i].setFocus(Qt.FocusReason.OtherFocusReason)
                    others[i].click()

    @property
    def colour(self):
        t = theme.now
        return t.ink if self.isChecked() or (hovered(self) and self.isEnabled()) else t.muted


class Segments(Choices):
    """Two to four short choices in a track; the chosen one stands up on a blue edge."""

    class Option(Pick):
        def __init__(self, text, icon):
            super().__init__(text)
            self.icon = icon
            if icon:
                self.setAccessibleName(text)
                self.setToolTip(text)

        def paintEvent(self, _):
            t, w = theme.now, self.width()
            with painting(self) as p:
                if self.isChecked():
                    box(p, 0, 2, w, 28, t.blue, 3)
                    box(p, 0, 0, w, 28, t.surface, 3)
                if self.icon:
                    icon(p, self.icon, (w - 20) / 2, 4, self.colour)
                else:
                    write(p, self.text(), 0, 0, w, 28, self.colour, align="centre")

    def __init__(self, name, options, at=0, icons=None, pad=12):
        super().__init__(name)
        for i, text in enumerate(options):
            self.put(Segments.Option(text, icons[i] if icons else None))
        self.pad = pad
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.choose(at)

    def _wide(self):
        m = QFontMetricsF(font(15))
        return [(20 if o.icon else m.horizontalAdvance(o.text())) + 2 * self.pad for o in self.options]

    def sizeHint(self):
        return QSize(round(sum(self._wide())) + 6 + 2 * (len(self.options) - 1) + 1, 36)

    minimumSizeHint = sizeHint

    def resizeEvent(self, _):
        wide = self._wide()
        more = (self.width() - 6 - 2 * (len(wide) - 1) - sum(wide)) / len(wide)
        x = 3.0
        for o, w in zip(self.options, wide):
            o.setGeometry(round(x), 3, round(x + w + more) - round(x), 30)
            x += w + more + 2

    def paintEvent(self, _):
        with painting(self) as p:
            box(p, 0, 0, self.width(), 36, theme.now.recess)


class Tabs(Choices):
    """What to draw: icons with a word under them, the chosen one on a blue line."""

    class Option(Pick):
        def __init__(self, text, icon):
            super().__init__(text)
            self.icon = icon

        def paintEvent(self, _):
            w = self.width()
            with painting(self) as p:
                icon(p, self.icon, (w - 24) / 2, 0, self.colour, 24)
                write(p, self.text(), 0, 28, w, 18, self.colour, 13, 600 if self.isChecked() else 500, "centre")
                if self.isChecked():
                    p.fillRect(0, 55, w, 3, theme.now.blue)

    def __init__(self, name, options):
        super().__init__(name)
        for text, i in options:
            self.put(Tabs.Option(text, i))
        self.choose(0)

    def sizeHint(self):
        return QSize(272, 58)

    def resizeEvent(self, _):
        n = len(self.options)
        for i, o in enumerate(self.options):
            a, b = round(self.width() * i / n), round(self.width() * (i + 1) / n)
            o.setGeometry(a, 0, b - a, 58)

    def paintEvent(self, _):
        with painting(self) as p:
            p.fillRect(0, 57, self.width(), 1, theme.now.rule)


def framed(p, picture, x, y, w, h, chosen):
    """A small picture with a thin line around it, or the blue frame when it is the chosen one."""
    t = theme.now
    p.drawPixmap(x, y, w, h, picture)
    if chosen:
        box(p, x - 5, y - 5, w + 10, h + 10, None, 6, t.blue, 3)
    else:
        box(p, x - 1, y - 1, w + 2, h + 2, None, 3, t.rule, 1)


class Rows(Choices):
    """Choices with a small picture, a name and a few words."""
    bleed = (5, 0, 0, 0)

    class Option(Pick):
        def __init__(self, name, words, picture):
            super().__init__(name)
            self.words, self.picture = words, QPixmap(str(picture))
            self.setAccessibleDescription(words)

        def paintEvent(self, _):
            t, w = theme.now, self.width()
            with painting(self) as p:
                framed(p, self.picture, 5, 5, 60, 40, self.isChecked())
                write(p, self.text(), 81, 6, w - 81, 20, t.ink, 15, 600 if self.isChecked() else 500)
                write(p, self.words, 81, 26, w - 81, 18, t.ink if hovered(self) else t.muted, 13, 400)

    def __init__(self, name, options):
        super().__init__(name)
        for o in options:
            self.put(Rows.Option(*o))
        self.choose(0)

    def sizeHint(self):
        return QSize(277, 50 * len(self.options))

    def resizeEvent(self, _):
        for i, o in enumerate(self.options):
            o.setGeometry(0, 50 * i, self.width(), 50)


class Thumbs(Choices):
    """Small pictures with their names, four in a row."""
    bleed = (5, 5, 5, 0)

    class Option(Pick):
        def __init__(self, name, picture):
            super().__init__(name)
            self.picture = picture

        def paintEvent(self, _):
            with painting(self) as p:
                framed(p, self.picture, 5, 5, 62, 44, self.isChecked())
                write(p, self.text(), 5, 53, 62, 18, self.colour, 13, 600 if self.isChecked() else 400)

    def __init__(self, name, options):
        super().__init__(name)
        for o in options:
            self.put(Thumbs.Option(*o))
        self.choose(-1)

    def sizeHint(self):
        n = (len(self.options) + 3) // 4
        return QSize(282, 5 + 66 * n + 12 * (n - 1))

    def resizeEvent(self, _):
        for i, o in enumerate(self.options):
            o.setGeometry(70 * (i % 4), 78 * (i // 4), 72, 72)


class PenDots(Choices):
    """Which of the four pens, shown as dots in their colours."""
    bleed = (0, 0, 8, 0)

    class Option(Pick):
        def paintEvent(self, _):
            with painting(self) as p:
                if self.isChecked():
                    box(p, 4, 4, 28, 28, None, 14, theme.now.blue, 3)
                elif hovered(self):
                    box(p, 4, 4, 28, 28, None, 14, theme.now.edge, 1)
                dot(p, 9, 9, 18, self.pen.color)

    def __init__(self, name="Pen"):
        """At most 112 px of name."""
        super().__init__(name)
        self.name = name
        for _ in range(4):
            self.put(PenDots.Option(""))

    def show_pens(self, pens, on, at):
        for o, pen, used in zip(self.options, pens, on):
            o.pen = pen
            o.setAccessibleName(pen.name)
            o.setToolTip(pen.name)
            o.setVisible(used)
        self.choose(at)
        self.resizeEvent(None)
        self.update()

    def sizeHint(self):
        return QSize(280, 36)

    def resizeEvent(self, _):
        x = self.width()
        for o in reversed(self.options):
            if not o.isHidden():
                x -= 36
                o.setGeometry(x, 0, 36, 36)
                x -= 4

    def paintEvent(self, _):
        with painting(self) as p:
            write(p, self.name, 0, 0, 112, 36, theme.now.ink)


class Steps(QWidget):
    """The four steps on one line: ink = done, blue = here."""
    bleed = NONE
    chosen = Signal(int)
    NAMES = ("Image", "Style", "Preview", "Plot")

    class Step(Button):
        def __init__(self, i, name):
            super().__init__(name)
            self.i, self.state = i, "later"

        def paintEvent(self, _):
            t, now, done = theme.now, self.state == "now", self.state == "done"
            with painting(self) as p:
                if now or done:
                    box(p, 0, 0, 28, 28, t.blue if now else t.ink, 14)
                else:
                    box(p, 0, 0, 28, 28, t.surface, 14, t.edge)
                if done:
                    icon(p, "tick", 6, 6, t.on_ink, 16, 2.6)
                else:
                    write(p, str(self.i + 1), 0, 0, 28, 28, t.on_blue if now else t.ink, 13, 600, "centre")
                over = hovered(self) and self.isEnabled()
                write(p, self.text(), 0, 32, 60, 18, t.ink if now or done or over else t.muted, 13, 600 if now else 500)

    def __init__(self):
        super().__init__()
        self.setAccessibleName("Steps")
        self.steps = [Steps.Step(i, n) for i, n in enumerate(self.NAMES)]
        for i, s in enumerate(self.steps):
            s.setParent(self)
            s.clicked.connect(lambda _=False, i=i: self.chosen.emit(i))
        self.show_at(0, 0)

    def sizeHint(self):
        return QSize(300, 50)

    @property
    def _far(self):
        """From one step to the next."""
        return max(80, (self.width() - 36) / 3) if self.width() > 300 else 80

    def resizeEvent(self, _):
        for i, s in enumerate(self.steps):
            s.setGeometry(round(self._far * i), 0, 60, 50)

    def show_at(self, at, most, least=0):
        """at: the step shown. Those from least to most can be opened now."""
        self.at = at
        for i, s in enumerate(self.steps):
            s.state = "done" if i < at else "now" if i == at else "later"
            s.setEnabled(least <= i <= most)
            s.setAccessibleDescription(f"Step {i + 1} of 4, " + {"done": "done", "now": "you are here", "later": "not done yet"}[s.state])
            s.update()
        self.update()

    def paintEvent(self, _):
        with painting(self) as p:
            for i in range(3):
                p.fillRect(round(self._far * i) + 34, 13, round(self._far) - 40, 2, theme.now.ink if i < self.at else theme.now.rule)


# ---------- how much

class Rail(QSlider):
    """A carriage on a rail. ticks: the marks under it, evenly spread, one less than there are of them. zero: how far along nothing is,
    where the blue begins."""
    bleed = NONE
    zero = 0.0

    def __init__(self, name, top, ticks=0):
        super().__init__(Qt.Orientation.Horizontal)
        self.setAccessibleName(name)
        self.setRange(0, top)
        self.setPageStep(max(1, top // 10))
        self.ticks = ticks
        self._grab, self._from = 0, None    # _from: where a finger came down that has not moved yet

    def sizeHint(self):
        return QSize(100, 30)

    minimumSizeHint = sizeHint

    def _x(self):
        return (self.width() - 14) * (self.sliderPosition() - self.minimum()) / max(1, self.maximum() - self.minimum())

    def _to(self, x):
        self.setSliderPosition(round(self.minimum() + x / max(1, self.width() - 14) * (self.maximum() - self.minimum())))

    def mousePressEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton:
            return e.ignore()
        x = e.position().x()
        self._grab = x - self._x() if 0 <= x - self._x() <= 14 or theme.touch else 7
        self.setSliderDown(True)
        if theme.touch:                     # it may only want to scroll: the carriage goes along once it moves sideways
            self._from = x
        else:
            self._to(x - self._grab)

    def mouseMoveEvent(self, e):
        x = e.position().x()
        if self.isSliderDown() and (self._from is None or abs(x - self._from) > SLIP):
            self._from = None
            self._to(x - self._grab)

    def mouseReleaseEvent(self, e):
        if self._from is not None and self.rect().contains(e.position().toPoint()):     # it did not go on to scroll the column
            self.mouseMoveEvent(e)
            if self._from is not None:      # only a tap: the carriage comes there
                self._to(self._from - 7)
        self._from = None
        self.setSliderDown(False)

    def wheelEvent(self, e):
        e.ignore()                          # the wheel scrolls the column, it must not change what it passes over

    def paintEvent(self, _):
        t, w, x, on = theme.now, self.width() - 14, self._x(), self.isEnabled()
        with painting(self) as p:
            if self.ticks:
                for i in range(self.ticks + 1):
                    p.fillRect(min(6 + w, int(7 + w * i / self.ticks)), 25, 1, 4, t.edge)
            p.fillRect(7, 11, w, 2, t.edge)
            if on:
                a, b = sorted((w * self.zero, x))
                box(p, 7 + a, 10.5, b - a, 3, t.blue, 0)
            box(p, x, 1, 14, 22, t.ink if on else t.edge, 2)
            box(p, x + 6, 7, 2, 10, t.on_ink, 0)


class Slider(QWidget):
    """A rail with its name and its value. changed: the user moved it, with the new value; held: the mouse took hold of it or let go."""
    bleed = NONE
    changed = Signal(float)
    held = Signal(bool)

    def __init__(self, name, low, high, step, show, ticks=0):
        super().__init__()
        self.name, self.show_value = name, show
        self.rail = Rail(name, 1)
        self.rail.setParent(self)
        self.range(low, high, step, ticks)
        self.rail.valueChanged.connect(self._moved)
        self.rail.sliderPressed.connect(lambda: self.held.emit(True))
        self.rail.sliderReleased.connect(lambda: self.held.emit(False))

    def call(self, name):
        if name != self.name:
            self.name = name
            self.rail.setAccessibleName(name)
            self.update()

    @property
    def value(self):
        return round(self.low + self.rail.value() * self.step, 6)

    def _moved(self):
        self._say()
        if not self._quiet:
            self.changed.emit(self.value)

    def _say(self):
        self.rail.setAccessibleDescription(self.show_value(self.value))
        self.update()

    def set(self, value):
        """Show this value, without a signal."""
        self._quiet = True
        self.rail.setValue(round((value - self.low) / self.step))
        self._quiet = False
        self._say()

    def range(self, low, high, step, ticks):
        self._quiet = True
        self.low, self.step, self.rail.ticks = low, step, ticks
        self.rail.zero = max(0, -low / (high - low))
        self.rail.setRange(0, round((high - low) / step))
        self.rail.setPageStep(max(1, self.rail.maximum() // 10))
        self._quiet = False

    def sizeHint(self):
        return QSize(272, 54)

    def resizeEvent(self, _):
        self.rail.setGeometry(0, 24, self.width(), 30)

    def paintEvent(self, _):
        t, w = theme.now, self.width()
        with painting(self) as p:
            write(p, self.name, 0, 0, w * .7, 20, t.ink)
            write(p, glue(self.show_value(self.value)), w * .5, 0, w * .5, 20, t.ink, align="right", even=True)


class Toggle(QCheckBox):
    """A switch with its name, and a line of help if needed. changed: the user switched it."""
    bleed = NONE
    changed = Signal(bool)

    def __init__(self, name, help=""):
        super().__init__(name)
        self.help = help
        self.setAccessibleDescription(help)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self._knob = Glide(self, 0)
        self.clicked.connect(self.changed)
        self.toggled.connect(lambda on: self._knob.to(20 if on else 0))

    def set(self, on):
        """Show it on or off, without a signal."""
        self.setChecked(on)

    def hitButton(self, at):
        return self.rect().contains(at)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.click()
        else:
            super().keyPressEvent(e)

    def sizeHint(self):
        return QSize(200, 38 if self.help else 36)

    minimumSizeHint = sizeHint

    def paintEvent(self, _):
        t, w, on, live = theme.now, self.width(), self.isChecked(), self.isEnabled()
        ink = t.ink if live else t.muted
        with painting(self) as p:
            if self.help:
                write(p, self.text(), 0, 0, w - 60, 20, ink)
                write(p, self.help, 0, 20, w - 60, 18, t.muted, 13, 400)
            else:
                write(p, self.text(), 0, 0, w - 60, 36, ink)
            y, blue = (self.height() - 24) // 2, on and live
            box(p, w - 44, y, 44, 24, t.blue if blue else t.recess, 4, t.blue if blue else t.edge)
            box(p, w - 41 + self._knob.value, y + 3, 18, 18, t.on_blue if blue else ink, 2)


# ---------- words and numbers

class Text(QLabel):
    """Words to read. head, group (over several sliders), label, body or small; a number stays with its unit."""
    bleed = NONE
    LOOK = {"head": (20, 600, "ink"), "group": (15, 600, "ink"), "label": (15, 500, "ink"), "body": (15, 400, "ink"), "small": (13, 400, "muted"), "note": (13, 400, "ink")}

    def __init__(self, text="", look="small", colour=None):
        super().__init__()
        size, weight, usual = self.LOOK[look]
        self.colour = colour or usual
        self.setFont(font(size, weight))
        self.setWordWrap(True)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setText(text)
        self.restyle()

    def setText(self, text):
        if glue(text) != self.text():
            super().setText(glue(text))

    def restyle(self):
        pal = QPalette(self.palette())
        pal.setColor(QPalette.ColorRole.WindowText, getattr(theme.now, self.colour))
        self.setPalette(pal)


class Readout(QWidget):
    """The big number with a few words, and something short at the right."""
    bleed = NONE

    def __init__(self):
        super().__init__()
        self.say("", "")

    def say(self, number, words, right="", busy=False):
        self.parts = glue(number), words, glue(right), busy
        self.setAccessibleName(" ".join(filter(None, (number, words, right))))
        self.update()

    def sizeHint(self):
        return QSize(272, 32)

    def paintEvent(self, _):
        t, (number, words, right, busy) = theme.now, self.parts
        x = QFontMetricsF(font(28, 500, True)).horizontalAdvance(number)
        with painting(self) as p:
            write(p, number, 0, 0, self.width(), 32, t.muted if busy else t.ink, 28, 500, even=True)
            x += 8 if number else 0
            write(p, words, x, 10, self.width() - x, 18, t.muted, 13, 400)
            write(p, right, x, 8, self.width() - x, 20, t.ink, align="right", even=True)


class Progress(QProgressBar):
    bleed = NONE

    def __init__(self, name):
        super().__init__()
        self.setAccessibleName(name)
        self.setRange(0, 1000)

    def sizeHint(self):
        return QSize(100, 8)

    minimumSizeHint = sizeHint

    def paintEvent(self, _):
        with painting(self) as p:
            box(p, 0, 0, self.width(), 8, theme.now.recess, 2)
            box(p, 0, 0, self.width() * max(0, self.value()) / 1000, 8, theme.now.blue, 2)


class Order(QWidget):
    """The pens in the order they draw, and how far each one goes. now: which one draws; past the last: all are done."""
    bleed = NONE

    def __init__(self):
        super().__init__()
        self.pens, self.now = [], 0

    def show_pens(self, pens, now):
        """pens: (name, colour, metres)."""
        if (pens, now) != (self.pens, self.now):
            grown = len(pens) != len(self.pens)
            self.pens, self.now = pens, now
            state = ["done" if i < now else "drawing now" if i == now else "to do" for i in range(len(pens))]
            self.setAccessibleName("Pens in the order they draw: " + "; ".join(f"{n}, {far}, {s}" for (n, _, far), s in zip(pens, state)))
            if grown:
                self.updateGeometry()
            self.update()

    def sizeHint(self):
        return QSize(272, 36 * len(self.pens))

    def paintEvent(self, _):
        t, w = theme.now, self.width()
        with painting(self) as p:
            for i, (name, colour, far) in enumerate(self.pens):
                y, here, ink = 36 * i, i == self.now, t.ink if i <= self.now else t.muted
                dot(p, 0, y + 11, 14, colour)
                wide = min(QFontMetricsF(font(15, 600 if here else 500)).horizontalAdvance(name), w - 130)
                write(p, name, 26, y, wide, 36, ink, 15, 600 if here else 500)
                if here:
                    p.fillRect(26, y + 28, round(wide), 3, t.blue)
                write(p, far, w - 110, y, 78, 36, ink, 15, 600 if here else 400, "right", True)
                if i < self.now:
                    icon(p, "tick", w - 20, y + 8, t.ink)


# ---------- fields

class Box(QWidget):
    """The frame of a field, around something that takes the typing."""
    bleed = NONE

    def __init__(self, inner, unit="", left=None, right=None):
        super().__init__()
        self.inner, self.unit, self.sides = inner, unit, (left, right)
        inner.ring = self
        for w in (left, inner, right):
            if w:
                w.setParent(self)
        self.setFocusProxy(inner)

    def sizeHint(self):
        return QSize(132, 36)

    def resizeEvent(self, _):
        a, b = 11, self.width() - 11
        for w, x in zip(self.sides, (0, self.width() - 36)):
            if w:
                w.setGeometry(x, 0, 36, 36)
        if self.sides[0]:
            a, b = 36, self.width() - 36
        if self.unit:
            b -= 28
        self.inner.setGeometry(a, 1, b - a, 34)

    def paintEvent(self, _):
        t = theme.now
        with painting(self) as p:
            box(p, 0, 0, self.width(), 36, t.surface, 4, t.edge)
            if self.unit:
                write(p, self.unit, self.width() - 60, 0, 48, 36, t.muted, 13, 400, "right")


def clear(edit):
    """Take the frame and ground off a text field; Box draws them."""
    pal = QPalette(edit.palette())
    pal.setColor(QPalette.ColorRole.Base, Qt.GlobalColor.transparent)
    for role, colour in ((QPalette.ColorRole.Text, theme.now.ink), (QPalette.ColorRole.Highlight, theme.now.blue),
                         (QPalette.ColorRole.HighlightedText, theme.now.on_blue), (QPalette.ColorRole.PlaceholderText, theme.now.muted)):
        pal.setColor(role, colour)
    edit.setPalette(pal)


class Typed:
    """A field that is typed in. The enter key of a phone's keyboard closes the keyboard; it doesn't go on to the next part."""
    def inputMethodQuery(self, what):
        return Qt.EnterKeyType.EnterKeyDone.value if what == Qt.InputMethodQuery.ImEnterKeyType else super().inputMethodQuery(what)


class Line(Typed, QLineEdit):
    """One line to type in. changed: the user is done, with the new text."""
    changed = Signal(str)

    def __init__(self, name, text="", words=True):
        """words: False for an address and the like, which a phone must not correct."""
        super().__init__(text)
        self.setAccessibleName(name)
        if not words:
            self.setInputMethodHints(Qt.InputMethodHint.ImhNoPredictiveText | Qt.InputMethodHint.ImhNoAutoUppercase)
        self.setFrame(False)
        self.setFont(font(15, 400, True))
        self._old = text
        self.editingFinished.connect(self._done)
        self.restyle()

    def restyle(self):
        clear(self)

    def set(self, text):
        self._old = text
        if text != self.text():             # else the cursor would jump to the end
            self.setText(text)

    def _done(self):
        if self.text() != self._old:
            self._old = self.text()
            self.changed.emit(self._old)


class Number(Typed, QDoubleSpinBox):
    """A number with − and + beside it; it can be typed too."""
    changed = Signal(float)

    def __init__(self, name, low, high, step, unit="", decimals=0, short=False):
        """short: 0.4 instead of 0.40"""
        super().__init__()
        self.short = short
        self.setAccessibleName(name)
        self.setLocale(QLocale(QLocale.Language.English, QLocale.Country.UnitedKingdom))
        self.setGroupSeparatorShown(False)
        self.setDecimals(decimals)
        self.setRange(low, high)
        self.setSingleStep(step)
        self.setSuffix(f"\u00a0{unit}" if unit and unit != "°" else unit)
        self.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setFrame(False)
        self.setFont(font(15, 400, True))
        self.setKeyboardTracking(False)     # tells of the number once it is typed whole
        self._quiet = False
        self.valueChanged.connect(self._moved)
        self.lineEdit().cursorPositionChanged.connect(self._before_unit)
        self.minus, self.plus = IconKey("minus", f"{name}: less"), IconKey("plus", f"{name}: more")
        for k, way in ((self.minus, -1), (self.plus, 1)):
            k.setAutoRepeat(True)
            k.setFocusPolicy(Qt.FocusPolicy.NoFocus)        # the arrow keys do the same
            k.clicked.connect(lambda _=False, way=way: self.stepBy(way))
        self._ends()
        self.restyle()

    def textFromValue(self, v):
        return f"{v:g}" if self.short else super().textFromValue(v)

    def framed(self):
        return Box(self, left=self.minus, right=self.plus)

    def restyle(self):
        clear(self)

    def set(self, value):
        self._quiet = True
        self.setValue(value)
        self._quiet = False
        self._ends()

    def range(self, low, high):
        self._quiet = True
        self.setRange(low, high)
        self._quiet = False
        self._ends()

    def _ends(self):
        self.minus.setEnabled(self.value() > self.minimum())
        self.plus.setEnabled(self.value() < self.maximum())

    def _moved(self, v):
        self._ends()
        if not self._quiet:
            self.changed.emit(v)

    def _before_unit(self):
        """Behind the unit no digit is taken, and a phone's keyboard puts the cursor there after a key that the number refuses."""
        edit, end = self.lineEdit(), len(self.text()) - len(self.suffix())
        if edit.cursorPosition() > end and not edit.hasSelectedText():
            edit.setCursorPosition(end)

    def validate(self, text, at):
        return super().validate(text.replace(",", "."), at)         # 0,65 is 0.65

    def focusInEvent(self, e):
        super().focusInEvent(e)
        if theme.touch:
            QTimer.singleShot(0, self.selectAll)                    # what is typed takes its place; first the tap puts the cursor somewhere

    def wheelEvent(self, e):
        e.ignore()


class Pager(QWidget):
    """Which one of several is shown. changed: the user wants to see this one."""
    bleed = (8, 0, 8, 0)
    changed = Signal(int)

    def __init__(self, what):
        super().__init__()
        self.at, self.text = 0, ""
        self.back, self.next = IconKey("back", f"{what} before".capitalize()), IconKey("next", f"Next {what}")
        for k, way in ((self.back, -1), (self.next, 1)):
            k.setParent(self)
            k.clicked.connect(lambda _=False, way=way: self.changed.emit(self.at + way))

    def show_at(self, at, of, text):
        self.at, self.text = at, text
        self.back.setEnabled(at > 0)
        self.next.setEnabled(at < of - 1)
        self.back.setVisible(of > 1)
        self.next.setVisible(of > 1)
        self.setAccessibleName(text)
        self.update()

    def sizeHint(self):
        return QSize(288, 36)

    def resizeEvent(self, _):
        self.back.move(self.width() - 72, 0)
        self.next.move(self.width() - 36, 0)

    def paintEvent(self, _):
        with painting(self) as p:
            write(p, self.text, 8, 0, self.width() - 88, 36, theme.now.ink, even=True)


class Select(QComboBox):
    """A list that opens. changed: the user chose another, with its place in the list. plain: in a table, without a frame."""
    bleed = NONE
    changed = Signal(int)
    opens = Signal()

    def __init__(self, name, plain=False):
        super().__init__()
        self.plain, self.short = plain, []
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setAccessibleName(name)
        self.setFont(font(15, 400, True))
        view = QListView()
        view.setFont(font(15, 400, True))
        self.setView(view)
        view.installEventFilter(self)
        self.setItemDelegate(QStyledItemDelegate(self))
        self.setMaxVisibleItems(8)
        self.activated.connect(self.changed)
        self.restyle()

    def restyle(self):
        self.setStyleSheet(theme.sheet(theme.LIST))

    def fill(self, options, at):
        """options: texts, or (text shown when closed, text in the list)."""
        self.blockSignals(True)
        self.clear()
        self.short = [o if isinstance(o, str) else o[0] for o in options]
        self.addItems([o if isinstance(o, str) else o[1] for o in options])
        self.setCurrentIndex(at)
        self.blockSignals(False)
        self.update()

    def showPopup(self):
        self.opens.emit()
        self.view().setMinimumWidth(self.view().sizeHintForColumn(0) + 30)
        super().showPopup()

    def mousePressEvent(self, e):
        if not theme.touch:                 # a finger opens the list as it lifts: it may be about to scroll, and lifting would close the list again
            super().mousePressEvent(e)

    def mouseReleaseEvent(self, e):
        super().mouseReleaseEvent(e)
        if theme.touch and self.rect().contains(e.position().toPoint()):
            self.showPopup()

    def eventFilter(self, _, e):
        if e.type() == QEvent.Type.KeyPress and e.key() == Qt.Key.Key_Back:     # a phone's own way back closes the open list
            self.hidePopup()
            return True
        return False

    def wheelEvent(self, e):
        e.ignore()

    def sizeHint(self):
        return QSize(132, 36)

    def paintEvent(self, _):
        t, w, i = theme.now, self.width(), self.currentIndex()
        quiet = self.plain and not (hovered(self) or self.hasFocus())
        x = 8 if self.plain else 12
        with painting(self) as p:
            if not quiet:
                box(p, 0, 0, w, 36, t.surface, 4, t.edge)
                icon(p, "down", w - 32 + 4 * self.plain, 8, t.ink if self.isEnabled() else t.muted)
            if i >= 0:
                write(p, self.short[i], x, 0, w - x - (4 if quiet else 30), 36, t.ink if self.isEnabled() else t.muted, 15, 400, even=True)


class Titled(QWidget):
    """Something with its name above it."""
    bleed = NONE

    def __init__(self, name, inner):
        super().__init__()
        self.name, self.inner = name, inner
        inner.setParent(self)

    def sizeHint(self):
        return QSize(self.inner.sizeHint().width(), 28 + self.inner.sizeHint().height())

    def resizeEvent(self, _):
        self.inner.setGeometry(0, 28, self.width(), self.height() - 28)

    def paintEvent(self, _):
        with painting(self) as p:
            write(p, self.name, 0, 0, self.width(), 20, theme.now.ink)


# ---------- putting parts together

def size_of(w, width):
    """How high it wants to be at this width."""
    return w.heightForWidth(width) if w.hasHeightForWidth() else w.sizeHint().height()


class Stack(QWidget):
    """Parts under each other. Each one brings the gap above it; hidden ones take no room. wide: the room they have between the sides."""
    bleed = NONE

    def __init__(self, width=272, side=0, top=0, bottom=0):
        super().__init__()
        self.wide, self.side, self.top, self.bottom = width, side, top, bottom
        self.most, self.parts = width, []

    def within(self, width):
        """Not wider than this, with its sides."""
        self.wide = min(self.most, width - 2 * self.side)

    def add(self, part, gap=0, fit=False):
        """fit: only as wide as it needs to be."""
        part.setParent(self)
        self.parts.append((part, gap, fit))
        return part

    def _run(self, place):
        y, first = self.top, True
        for part, gap, fit in self.parts:
            if part.isHidden():
                continue
            left, up, right, down = part.bleed
            w = min(self.wide, part.sizeHint().width()) if fit else self.wide
            h = size_of(part, w + left + right) - up - down
            y += 0 if first else gap
            first = False
            if place:
                part.setGeometry(self.side - left, y - up, w + left + right, h + up + down)
            y += h
        return y + self.bottom

    def sizeHint(self):
        return QSize(self.wide + 2 * self.side, self._run(False))

    minimumSizeHint = sizeHint

    def place(self):
        self._run(True)
        self.updateGeometry()

    def resizeEvent(self, _):
        self._run(True)

    def event(self, e):
        if e.type() == QEvent.Type.LayoutRequest:
            self.place()
        return super().event(e)


class Row(QWidget):
    """Parts beside each other, sharing the width. share: how much of it each takes; 0 keeps its own width."""

    def __init__(self, *parts, gap=12, share=None):
        super().__init__()
        self.parts, self.gap, self.share = parts, gap, share or [1] * len(parts)
        self.bleed = (0, max(p.bleed[1] for p in parts), 0, 0)
        for p in parts:
            p.setParent(self)

    def sizeHint(self):
        return QSize(sum(p.sizeHint().width() for p in self.parts) + self.gap * (len(self.parts) - 1),
                     max(p.sizeHint().height() + self.bleed[1] - p.bleed[1] for p in self.parts))

    def resizeEvent(self, _):
        there = [(p, s) for p, s in zip(self.parts, self.share) if not p.isHidden()]
        own = sum(p.sizeHint().width() for p, s in there if not s)
        free = self.width() - own - self.gap * (len(there) - 1)
        whole, x = sum(s for _, s in there) or 1, 0.0
        for p, s in there:
            w = free * s / whole if s else p.sizeHint().width()
            y = self.bleed[1] - p.bleed[1]
            p.setGeometry(round(x), y, round(x + w) - round(x), p.sizeHint().height())
            x += w + self.gap

    def event(self, e):
        if e.type() == QEvent.Type.LayoutRequest:
            self.resizeEvent(None)
            self.updateGeometry()
        return super().event(e)


def flick(area):
    """Let a finger scroll it."""
    area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    s, P = QScroller.scroller(area.viewport()), QScrollerProperties
    how, metric, still = s.scrollerProperties(), P.ScrollMetric, P.OvershootPolicy.OvershootAlwaysOff
    for what, value in ((metric.MousePressEventDelay, .12), (metric.DragStartDistance, .0015), (metric.HorizontalOvershootPolicy, still),
                        (metric.VerticalOvershootPolicy, still)):                   # in seconds and metres
        how.setScrollMetric(what, value)
    s.setScrollerProperties(how)
    QScroller.grabGesture(area.viewport(), QScroller.ScrollerGestureType.LeftMouseButtonGesture)


def still(area):
    """For one that is hidden: while it glides on, Qt lets no other one scroll in its place."""
    QScroller.scroller(area.viewport()).stop()


class Scroll(QScrollArea):
    """Shows a part that may be too high. more: whether something is hidden above or below."""
    more = Signal()

    def __init__(self, inner):
        super().__init__()
        self.setFrameShape(QScrollArea.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setWidgetResizable(True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setWidget(inner)
        inner.setAutoFillBackground(False)
        self.viewport().setAutoFillBackground(False)
        bar = self.verticalScrollBar()
        bar.setSingleStep(24)
        bar.valueChanged.connect(self.more)
        bar.rangeChanged.connect(self.more)
        self.restyle()
        if theme.touch:
            flick(self)

    def hideEvent(self, _):
        if theme.touch:
            still(self)

    def viewportEvent(self, e):
        if e.type() == QEvent.Type.ScrollPrepare:           # Qt itself does not scroll from a rail
            bar = self.verticalScrollBar()
            e.setViewportSize(QSizeF(self.viewport().size()))
            e.setContentPosRange(QRectF(0, 0, 0, bar.maximum()))
            e.setContentPos(QPointF(0, bar.value()))
            e.accept()
            return True
        return super().viewportEvent(e)

    def restyle(self):
        self.verticalScrollBar().setStyleSheet(theme.sheet(theme.BAR))

    def hidden(self):
        """(above, below)"""
        bar = self.verticalScrollBar()
        return bar.value() > bar.minimum(), bar.value() < bar.maximum()


def focusable(widget):
    """The parts of a widget that Tab goes through, in order."""
    return [w for w in widget.findChildren(QWidget) if w.isVisibleTo(widget) and w.isEnabled() and w.focusPolicy() & Qt.FocusPolicy.TabFocus
            and (isinstance(w, (QAbstractButton, QLineEdit, QSlider, QComboBox, QAbstractSpinBox)) or w.metaObject().className() == "Typing")]
