"""Settings, the pens, and the small panel of a slot in the rack."""
import threading
import time

from PySide6.QtCore import QSize, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFontMetricsF
from PySide6.QtWidgets import QWidget

from .. import __version__
from ..core.pens import PEN_TYPES, STRENGTH, WIDTH, Pen
from ..core.picture import ASSETS
from ..core.settings import CHOICES, RANGES
from ..link import usb, wifi
from ..link.job import Problem
from . import theme
from .controls import (NONE, Box, Button, Choices, IconKey, Key, Line, Link, Number, Pick, Row, Scroll, Segments, Select, Stack, Text, Titled, Toggle,
                       hovered)
from .overlay import Over, Panel, Question, Reading
from .steps import Note
from .theme import box, dot, either, font, icon, painting, write

FIRMWARE = 80                               # steps per mm that the plotter's firmware is made for
NARROW = 480                                # px; with less, things go under each other instead of beside each other

# colours that pens are sold in
COLOURS = (("Black", "#26262b"), ("Dark grey", "#5b5f63"), ("Grey", "#96999c"), ("Light grey", "#c4c6c7"), ("Brown", "#6b4226"), ("Ochre", "#b9822e"), ("Dark red", "#8c1c1c"),
           ("Red", "#c8322b"), ("Orange", "#ee7623"), ("Apricot", "#f5a65b"), ("Yellow", "#f2c318"), ("Lemon", "#f7e44c"), ("Lime", "#a8c93a"), ("Green", "#2f9e44"),
           ("Dark green", "#1d5e35"), ("Turquoise", "#17a398"), ("Cyan", "#12a8c9"), ("Light blue", "#6fb7e9"), ("Blue", "#1f5fc4"), ("Dark blue", "#1b2f6b"), ("Violet", "#5b3a9e"),
           ("Lilac", "#a98fd6"), ("Magenta", "#d6338a"), ("Pink", "#f08cb4"))


class Setting(QWidget):
    """A name with a line of help, and what it is set with: at the right, or below where the screen is narrow."""
    bleed = NONE

    def __init__(self, name, help, control, wide=168):
        super().__init__()
        self.name, self.help, self.control, self.wide = name, Text(help), control, wide
        for w in (self.help, control):
            w.setParent(self)
        self.help.setVisible(bool(help))

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        if w >= NARROW:
            return 38 if self.help.text() else 36
        return 64 + (self.help.heightForWidth(w) if self.help.text() else 0)

    def sizeHint(self):
        return QSize(560, self.heightForWidth(560))

    def resizeEvent(self, _):
        w, h = self.width(), self.height()
        beside = w >= NARROW
        self.help.setGeometry(0, 20, w - self.wide - 16 if beside else w, 18 if beside else h - 64)
        self.control.setGeometry(*(w - self.wide, (h - 36) // 2, self.wide, 36) if beside else (0, h - 36, w, 36))

    def paintEvent(self, _):
        w = self.width() - (self.wide + 16 if self.width() >= NARROW else 0)
        with painting(self) as p:
            write(p, self.name, 0, 0, w, 36 if self.width() >= NARROW and not self.help.text() else 20, theme.now.ink)


class Nav(Choices):
    """The pages of the settings, under each other. alone: there is nothing beside them, a page opens in their place."""
    alone = False

    class Option(Pick):
        def paintEvent(self, _):
            t, on, w, h = theme.now, self.isChecked(), self.width(), self.height()
            with painting(self) as p:
                if self.parentWidget().alone:
                    write(p, self.text(), 0, 0, w - 28, h, t.ink)
                    icon(p, "next", w - 20, (h - 20) / 2, t.muted)
                    return p.fillRect(0, h - 1, w, 1, t.rule)
                write(p, self.text(), 12, 0, w - 12, 36, self.colour, 15, 600 if on else 500)
                if on:
                    p.fillRect(12, 28, round(QFontMetricsF(font(15, 600)).horizontalAdvance(self.text())), 3, t.blue)

    def __init__(self, names):
        super().__init__("Settings")
        for n in names:
            self.put(Nav.Option(n))

    def resizeEvent(self, _):
        high = self.height() // len(self.options)
        for i, o in enumerate(self.options):
            o.setGeometry(0, high * i, self.width(), high)


class ColourKey(Button):
    """A pen's dot; a click opens the colours."""

    def __init__(self, pen):
        super().__init__("")
        self.pen = pen
        self.setToolTip("Change the colour")

    def sizeHint(self):
        return QSize(36, 36)

    def paintEvent(self, _):
        with painting(self) as p:
            if hovered(self):
                box(p, 2, 2, 32, 32, None, 16, theme.now.edge)
            dot(p, 9, 9, 18, self.pen.color)


class ColourPanel(Over):
    """The colours pens are sold in, and any other as a number."""
    picked = Signal(str)

    class Swatch(Button):
        def __init__(self, name, colour):
            super().__init__("")
            self.paint = colour
            self.setAccessibleName(name)
            self.setToolTip(name)

        def paintEvent(self, _):
            w = self.width()
            with painting(self) as p:
                if hovered(self):
                    box(p, 1, 1, w - 2, w - 2, None, w / 2 - 1, theme.now.edge)
                dot(p, 5, 5, w - 10, self.paint)

    class Grid(QWidget):
        bleed = (5, 5, 5, 5)

        def __init__(self, picked, size):
            super().__init__()
            self.size_ = size
            for i, (name, colour) in enumerate(COLOURS):
                s = ColourPanel.Swatch(name, colour)
                s.setParent(self)
                s.setGeometry(size * (i % 6), size * (i // 6), size, size)
                s.clicked.connect(lambda _=False, c=colour: picked(c))

        def sizeHint(self):
            return QSize(6 * self.size_, 4 * self.size_)

    def __init__(self, window, pen, at):
        size = either(32, 40)
        panel = Panel(6 * size - 10, 16, 16, 16)
        super().__init__(window, f"Colour of {pen.name}", panel, scrim=False)
        self.at = at
        panel.add(ColourPanel.Grid(self._pick, size))
        self.line = Line("Colour as a number", pen.color, words=False)
        self.line.setMaxLength(7)
        self.line.changed.connect(self._typed)
        panel.add(Titled("Any other, as #rrggbb", Box(self.line)), 12)

    def _pick(self, colour):
        self.picked.emit(colour)
        self.close_it()

    def _typed(self, text):
        text = "#" + text.strip().lstrip("#").lower()
        if QColor.isValidColorName(text) and len(text) == 7:
            self._pick(text)

    def arrange(self):
        w, h, room = self.panel.sizeHint().width(), self.panel.sizeHint().height(), self.parentWidget().rect().adjusted(8, 8, -8, -8)
        x, y = min(self.at.x(), room.right() + 1 - w), min(self.at.y(), room.bottom() + 1 - h)
        self.panel.setGeometry(max(room.x(), x), max(room.y(), y), w, h)


class Cell(Box):
    """A value in the table: looks like plain text until the mouse or the keyboard is on it."""

    def __init__(self, inner):
        super().__init__(inner)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)

    def resizeEvent(self, _):
        self.inner.setGeometry(7, 1, self.width() - 9, 34)

    def paintEvent(self, _):
        with painting(self) as p:
            if hovered(self) or self.inner.hasFocus():
                box(p, 0, 0, self.width(), 36, theme.now.surface, 4, theme.now.edge)


class PenTable(QWidget):
    """Every pen, one in a row; on a narrow screen its name is over the rest."""
    bleed = (9, 0, 8, 0)
    changed = Signal()
    remove = Signal(object)
    COLUMNS = (("Pen", .29), ("Type", .23), ("Width", .16), ("Strength", .16), ("Slot", .10))

    def __init__(self, window):
        super().__init__()
        self.window_, self.rows = window, []

    def fill(self, settings):
        """New rows only for other pens: a field that is tapped next must not go away because the one before has changed something."""
        pens = [(p, ", ".join(str(i + 1) for i, k in enumerate(settings.slots) if k == p.id)) for p in settings.library]
        if [(id(p), slots) for p, slots in pens] != [(id(p), slots) for p, _, slots in self.rows]:
            for _, parts, _ in self.rows:
                for w in parts:
                    w.hide()
                    w.deleteLater()
            self.rows = [(p, self._row(p, bool(slots)), slots) for p, slots in pens]
            self.resizeEvent(None)
            self.updateGeometry()
        for pen, (colour, name, kind, wide, strong, *bin_), _ in self.rows:
            for w, what in ((colour, "Colour of"), (name.inner, "Name of"), (kind, "Type of"), (wide.inner, "Width of"), (strong.inner, "Strength of")):
                w.setAccessibleName(f"{what} {pen.name}")
            for w in bin_:
                w.call(f"Delete {pen.name}")
            name.inner.set(pen.name)
            kind.setCurrentIndex(list(PEN_TYPES).index(pen.type))
            wide.inner.set(pen.width)
            strong.inner.set(pen.strength * 100)
        self.update()

    def _row(self, pen, used):
        colour, name, kind = ColourKey(pen), Line(""), Select("", plain=True)
        colour.clicked.connect(lambda: self._colour(pen, colour))
        name.setFont(font(15))
        name.changed.connect(lambda text: self._name(pen, name, text))
        kind.fill([t.name for t in PEN_TYPES.values()], 0)
        kind.changed.connect(lambda i: self._kind(pen, list(PEN_TYPES)[i]))
        wide = Number("", *WIDTH, .05, "mm", 2, short=True)
        wide.changed.connect(lambda v: self._set(pen, width=round(v, 2)))
        strong = Number("", STRENGTH[0] * 100, STRENGTH[1] * 100, 5, "%")
        strong.changed.connect(lambda v: self._set(pen, strength=round(v / 100, 2)))
        for n in (wide, strong):
            n.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        parts = [colour, Cell(name), kind, Cell(wide), Cell(strong)]
        if not used:
            parts.append(IconKey("bin", ""))
            parts[-1].clicked.connect(lambda: self.remove.emit(pen))
        for w in parts:
            w.setParent(self)
            w.show()
        return parts

    def _set(self, pen, **new):
        for k, v in new.items():
            setattr(pen, k, v)
        self.changed.emit()

    def _name(self, pen, field, text):
        text = text.strip()
        if text:
            self._set(pen, name=text[:40])
        field.set(pen.name)

    def _kind(self, pen, kind):
        t = PEN_TYPES[kind]
        self._set(pen, type=kind, width=t.width, strength=t.strength)

    def _colour(self, pen, key):
        panel = ColourPanel(self.window_, pen, key.mapTo(self.window_, key.rect().bottomLeft()))
        panel.picked.connect(lambda c: self._set(pen, color=c))
        panel.open()

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return 26 + (41 if w >= NARROW else 81) * len(self.rows)

    def sizeHint(self):
        return QSize(577, self.heightForWidth(577))

    def _x(self):
        w, x, out = self.width() - 17, 9.0, []
        if w < NARROW:
            return [9, 41, 41 + round(.515 * (w - 32)), 41 + round(.79 * (w - 32)), w + 9, w + 9]
        for _, share in self.COLUMNS:
            out.append(round(x))
            x += w * share
        return out + [round(x)]

    def resizeEvent(self, _):
        x, one = self._x(), self.width() >= NARROW
        for i, (_, parts, _) in enumerate(self.rows):
            y = 29 + (41 if one else 81) * i
            places = [(x[0] - 9, 36), (x[0] + 24, x[1] - x[0] - 32 if one else self.width() - 105)]
            places += [(x[c] - 8, x[c + 1] - x[c] - (4 if one else 0)) for c in (1, 2, 3)] + [(self.width() - 36, 36)]
            for k, (w, (a, wide)) in enumerate(zip(parts, places)):
                w.setGeometry(a, y + (38 if not one and k in (2, 3, 4) else 0), wide, 36)

    def paintEvent(self, _):
        t, x, one = theme.now, self._x(), self.width() >= NARROW
        with painting(self) as p:
            for (name, _), a in list(zip(self.COLUMNS, x)) if one else zip(self.COLUMNS[1:4], x[1:4]):
                write(p, name, a, 0, 100 if one else self.width() - a, 18, t.muted, 13, 400)
            for i, (_, _, slots) in enumerate(self.rows):
                y = 26 + (41 if one else 81) * i
                p.fillRect(9, y, self.width() - 17, 1, t.rule)
                if one:
                    write(p, slots or "none", x[4], y + 3, 60, 36, t.ink if slots else t.muted, 15, 400, even=True)
                elif slots:
                    write(p, f"Slot {slots}", self.width() - 78, y + 3, 70, 36, t.ink, 13, 400, "right", True)


class SettingsView(Over):
    """All settings; every change counts at once."""
    PAGES = ("Connection", "Pens", "Pen lift", "Rack", "Speed", "Motors", "This app")
    _tested = Signal(object)
    HIGH, WIDE = 520, 560

    def __init__(self, window, work, page=0):
        """page: on a narrow screen -1 is the list of the pages."""
        super().__init__(window, "Settings", Card())
        self.work = work
        self.nav = Nav(self.PAGES)
        self.nav.changed.connect(self.show_page)
        self.shut, self.up = IconKey("close", "Close settings"), Link("Settings", "back", False)
        for w in (self.nav, self.up, self.shut):
            w.setParent(self.panel)
        self.up.clicked.connect(self.back)
        self.shut.clicked.connect(self.close_it)
        self.pages = [self._connection(), self._pens(), self._lift(), self._rack(), self._speed(), self._motors(), self._app()]
        self.scrolls = [Scroll(p) for p in self.pages]
        for s in self.scrolls:
            s.setParent(self.panel)
        self._tested.connect(self._answer)
        self.show_page(page)

    def show_page(self, i):
        self.nav.choose(i)
        self.panel.title = self.PAGES[i] if i >= 0 else ""
        for k, s in enumerate(self.scrolls):
            s.setVisible(k == i)
        self.panel.update()
        self.arrange()

    def open(self):
        super().open(self.nav.options[max(0, self.nav.at)])

    def back(self):
        if self.nav.alone and self.nav.at >= 0:
            self.show_page(-1)
        else:
            self.close_it()

    def arrange(self):
        """In the middle; as high as the longest page needs, if there is room. On a phone it fills the screen."""
        if not hasattr(self, "scrolls"):
            return
        self.nav.alone = self.panel.whole = self.parentWidget().narrow
        there = self.nav.at >= 0
        if not there and not self.nav.alone:
            return self.show_page(0)
        self.up.setVisible(self.nav.alone and there)
        self.nav.setVisible(not (self.nav.alone and there))
        for p in self.pages:
            p.within(self.parentWidget().rect().width() if self.nav.alone else 999)
        if self.nav.alone:
            r = self.parentWidget().rect()
            x, y, w = r.x() + 24, r.y() + 10, r.width() - 48
            self.panel.setGeometry(self.rect())
            self.panel.corner = x, y
            self.up.setGeometry(x, y, self.up.sizeHint().width(), 36)
            self.shut.setGeometry(x + w - 28, y, 36, 36)
            self.nav.setGeometry(x, y + 46, w, 52 * len(self.PAGES))
            for s in self.scrolls:
                s.setGeometry(r.x(), y + 82, r.width(), r.bottom() + 1 - y - 82)
            return
        w = min(808, self.width() - 32)
        h = min(max([self.HIGH] + [p.sizeHint().height() + 74 for p in self.pages]), self.height() - 32)
        self.panel.setGeometry((self.width() - w) // 2, (self.height() - h) // 2, w, h)
        self.nav.setGeometry(12, 62, 160, 36 * len(self.PAGES))
        self.shut.setGeometry(w - 52, 19, 36, 36)
        for s in self.scrolls:
            s.setGeometry(185, 66, w - 186, h - 67)

    # ----- pages

    def _page(self):
        return Stack(self.WIDE, 24, 8, 24)

    def _number(self, page, key, name, help, unit):
        """A number out of the settings."""
        low, high, step = RANGES[key]
        n = Number(name, low, high, step, unit)
        n.set(getattr(self.work.settings, key))
        n.changed.connect(lambda v: self.work.set(**{key: int(v) if v == int(v) else v}))
        page.add(Setting(name, help, n.framed()), either(16, 24))
        return n

    def _connection(self):
        s, w, page = self.work.settings, self.work, self._page()
        self.link = Segments("Connect with", ["USB cable", "Wi-Fi"], CHOICES["link"].index(s.link))
        page.add(Titled("Connect with", self.link), fit=True)
        self.link.changed.connect(self._link)
        if usb.system.NAMED:
            self.port, self.baud = Select("Port"), Select("Baud rate")
            self.baud.fill([str(b) for b in CHOICES["baud"]], CHOICES["baud"].index(s.baud))
            self.baud.changed.connect(lambda i: w.set(baud=CHOICES["baud"][i]))
            self.port.changed.connect(lambda i: self._changed(port=self.ports[i]))
            self.port.opens.connect(self._list_ports)
            self.cable = page.add(Row(Titled("Port", self.port), Titled("Baud rate", self.baud), gap=16), 24)
            self._list_ports()
        else:
            self.cable = page.add(Text("Put the plotter’s USB cable into this phone. If the plug doesn’t fit, you need a USB adapter (OTG)."), 24)
        self.host = Line("Address", s.host, words=False)
        self.host.changed.connect(self._host)
        self.radio = page.add(Titled("Address", Box(self.host)), 24)
        self.radio_help = page.add(Text("On the plotter’s own network, called ESP3D, it is 192.168.0.1."), 8)
        self.test = page.add(Key("Test the connection"), 24, True)
        self.test.clicked.connect(self._test)
        self.answer = page.add(Note("tick"), 12)
        self.answer.hide()
        self._link(None)
        for part in (self.link, self.cable, self.radio, self.test):
            part.setEnabled(not w.running)
        return page

    def _link(self, i):
        if i is not None:
            self._changed(link=CHOICES["link"][i])
        cable = self.work.settings.link == "usb"
        self.cable.setVisible(cable)
        self.radio.setVisible(not cable)
        self.radio_help.setVisible(not cable)
        if hasattr(self, "pages"):
            self.pages[0].place()

    def _changed(self, **new):
        self.work.problem = None
        self.answer.hide()
        self.work.set(**new)

    def _host(self, text):
        self._changed(host=wifi.clean(text))
        self.host.set(self.work.settings.host)

    def _list_ports(self):
        now, there = self.work.settings.port, usb.system.ports()
        self.ports = [n for n, _, _ in there]
        texts = [(n, n + (f"   {what}" if what else "")) for n, what, _ in there]
        if now not in self.ports:
            self.ports.insert(0, now)
            texts.insert(0, (now, f"{now}   not connected"))
        self.port.fill(texts, self.ports.index(now))

    def _test(self):
        s = self.work.settings
        self.test.setEnabled(False)
        self.answer.say("usb" if s.link == "usb" else "wifi", "Asking the plotter…", "")
        self.answer.show()
        self.pages[0].place()
        link, port, baud, host = s.link, s.port, s.baud, s.host

        def ask():
            try:
                usb.test(port, baud) if link == "usb" else wifi.test(host)
                out = Problem("", "The plotter answers" + (f" at {host}" if link != "usb" else f" on {port}" if usb.system.NAMED else "") + ".")
            except Problem as e:
                out = e
            try:
                self._tested.emit(out)
            except RuntimeError:            # the settings are closed already
                pass
        threading.Thread(target=ask, daemon=True).start()

    def _answer(self, p):
        self.test.setEnabled(not self.work.running)
        if p.title:
            self.answer.say("warn", p.title, p.text, True)
        else:
            self.answer.say("tick", p.text, "")
        self.pages[0].place()

    def _pens(self):
        page = self._page()
        page.add(Text(either("Click", "Tap") + " a value to change it. Wider and stronger pens leave more space between lines."))
        self.table = page.add(PenTable(self.parentWidget()), 16)
        self.table.fill(self.work.settings)
        self.table.changed.connect(self._pens_changed)
        self.table.remove.connect(self._remove)
        add = page.add(Key("Add a pen", icon="plus"), 16, True)
        add.clicked.connect(self._add)
        return page

    def _pens_changed(self):
        self.work.set()
        self.table.fill(self.work.settings)

    def _add(self):
        self.work.settings.library.append(Pen(f"p{time.time_ns():x}", "New pen", "fine", "#26262b", PEN_TYPES["fine"].width, PEN_TYPES["fine"].strength))
        self._pens_changed()
        field = self.table.rows[-1][1][1].inner
        field.setFocus(Qt.FocusReason.OtherFocusReason)
        field.selectAll()

    def _remove(self, pen):
        self.work.settings.library.remove(pen)
        self._pens_changed()

    def _lift(self):
        page = self._page()
        self._number(page, "pen_up", "Pen up", "Angle of the small motor when the pen is off the paper", "°")
        self._number(page, "pen_down", "Pen down", "Angle at which the pen just touches the paper", "°")
        self._number(page, "servo_wait", "Wait after each move", "Time for the pen to arrive before the next line starts", "ms")
        return page

    def _rack(self):
        page = self._page()
        self._number(page, "spacing", "Slot spacing", "From one pen to the next", "mm")
        self._number(page, "dock", "Gap to the paper", "From the edge of the sheet to the parked holder", "mm")
        self._number(page, "slide", "Slide along the slot", "Along the L in the rack; minus is toward the front", "mm")
        self._number(page, "swap_speed", "Speed while changing pens", "Slow is safe: the holder clicks onto the pen", "mm/s")
        return page

    def _speed(self):
        page = self._page()
        self._number(page, "draw_speed", "Drawing", "Slower gives darker, smoother lines", "mm/s")
        self._number(page, "travel_speed", "With the pen up", "Between two lines", "mm/s")
        self._number(page, "acceleration", "Acceleration", "Lower it if lines shake after corners", "mm/s²")
        return page

    def _motors(self):
        w, s, page = self.work, self.work.settings, self._page()
        teeth = self._number(page, "teeth", "Teeth on the pulleys", "On both motors", "")
        micro = Segments("Microsteps", [str(m) for m in CHOICES["microsteps"]], CHOICES["microsteps"].index(s.microsteps), pad=6)
        micro.changed.connect(lambda i: (w.set(microsteps=CHOICES["microsteps"][i]), self._steps()))
        page.add(Setting("Microsteps", "How finely the motor drivers divide a step", micro), either(16, 24))
        teeth.changed.connect(lambda _: self._steps())
        self.steps = page.add(Note("tick"), 16)
        self._steps()
        switch = Segments("Y switch", ["Front", "Back"], CHOICES["y_switch"].index(s.y_switch), pad=6)
        switch.changed.connect(lambda i: w.set(y_switch=CHOICES["y_switch"][i]))
        page.add(Setting("Where the Y switch is", "If this is wrong, drawings come out mirrored", switch), 24)
        return page

    def _steps(self):
        n = self.work.settings.steps_per_mm
        if round(n, 2) == FIRMWARE:
            self.steps.say("tick", f"{FIRMWARE} steps per mm", "The same as in the plotter’s firmware.")
        else:
            self.steps.say("warn", f"{n:g} steps per mm", f"The plotter’s firmware is made for {FIRMWARE}. With other parts it has to be changed too, or drawings come out the wrong size.", True)

    def _app(self):
        w, s, page = self.work, self.work.settings, self._page()
        look = Segments("Colours of the " + either("window", "app"), ["Light", "Dark"], CHOICES["theme"].index(s.theme), pad=6)
        look.changed.connect(self._theme)
        page.add(Setting(look.accessibleName(), "", look))
        play = page.add(Toggle("Play the preview by itself", "As soon as the Preview step opens"), 16)
        play.set(s.autoplay)
        play.changed.connect(lambda on: w.set(autoplay=on))
        reset = page.add(Key("Reset all settings…"), 32, True)
        reset.clicked.connect(self._reset)
        page.add(Text("Puts everything back as it was at first, except your pens."), 8)
        page.add(Text(f"Drawing Robot {__version__}. Made with Qt and PySide6 (under the LGPL 3), Python, NumPy, Pillow and "
                      f"{either('pySerial', 'PyJNIus')}. "
                      "Letters: Saira, EMS Felix and EMS Allure (under the SIL Open Font License)."), 32)
        texts = ASSETS / "licences.txt"                     # drawing_robot.spec makes it when it packs the program
        if texts.exists():
            page.add(Link("Read the licences"), 4, True).clicked.connect(
                lambda: Reading(self.parentWidget(), "Licences", texts.read_text("utf8")).open() if theme.touch else QDesktopServices.openUrl(QUrl.fromLocalFile(str(texts))))
        return page

    def _theme(self, i):
        self.work.set(theme=CHOICES["theme"][i])
        theme.use(self.work.settings.theme)

    def _reset(self):
        q = Question(self.parentWidget(), "Reset all settings?", "Speeds, angles, rack and connection go back to how they were at first. Your pens stay.",
                     "Keep them", "Reset")
        q.said_yes.connect(self._do_reset)
        q.open()

    def _do_reset(self):
        self.work.reset()
        theme.use(self.work.settings.theme)
        self.close_it()


class Card(QWidget):
    """The settings' own card: the list of pages on the left, on the desk's colour. whole: it is the whole screen, and shows one of the two."""
    title, whole, corner = "", False, (0, 0)

    def paintEvent(self, _):
        t, w, h = theme.now, self.width(), self.height()
        with painting(self) as p:
            if self.whole:
                (x, y), title = self.corner, self.title or "Settings"
                p.fillRect(self.rect(), t.surface)
                return write(p, title, x, y + (46 if self.title else 5), 250, 26, t.ink, 20, 600)
            box(p, 0, 0, w, h, t.surface, 8, t.edge)
            box(p, 1, 1, 190, h - 2, t.ground, 7)
            p.fillRect(184, 1, 7, h - 2, t.surface)
            p.fillRect(184, 1, 1, h - 2, t.rule)
            write(p, "Settings", 24, 24, 150, 26, t.ink, 20, 600)
            write(p, self.title, 209, 24, 300, 26, t.ink, 20, 600)

    def sizeHint(self):
        return QSize(808, 520)


class PenChoices(Choices):
    """The library as a list, to put one of them into a slot."""

    class Option(Pick):
        def __init__(self, pen, words):
            super().__init__(pen.name)
            self.pen, self.words = pen, words
            self.setAccessibleDescription(words)

        def paintEvent(self, _):
            t, w, on = theme.now, self.width(), self.isChecked()
            with painting(self) as p:
                if hovered(self):
                    box(p, 0, 0, w, 36, t.recess)
                dot(p, 8, 11, 14, self.pen.color)
                right = QFontMetricsF(font(13, 400)).horizontalAdvance(self.words)
                name = min(QFontMetricsF(font(15, 600 if on else 500)).horizontalAdvance(self.text()), w - right - 54)
                write(p, self.text(), 34, 0, name, 36, t.ink, 15, 600 if on else 500)
                if on:
                    p.fillRect(34, 28, round(name), 3, t.blue)
                write(p, self.words, w - 8 - right, 0, right, 36, t.muted, 13, 400, "right")

    def __init__(self, name, settings, slot):
        super().__init__(name)
        for pen in settings.library:
            at = [i for i, k in enumerate(settings.slots) if k == pen.id and i != slot]
            kind = f"{PEN_TYPES[pen.type].name}, {pen.width:g}\u00a0mm"
            self.put(PenChoices.Option(pen, f"now in slot {at[0] + 1}" if at else kind))
        self.choose(next((i for i, p in enumerate(settings.library) if p.id == settings.slots[slot]), -1))

    def sizeHint(self):
        return QSize(272, 36 * len(self.options))

    def resizeEvent(self, _):
        for i, o in enumerate(self.options):
            o.setGeometry(0, 36 * i, self.width(), 36)


class SlotPanel(Over):
    """Which pen is in a slot of the rack, and whether it is used. Taking a pen from another slot swaps the two."""
    edit = Signal()

    def __init__(self, window, work, slot, at):
        panel = SlotCard()
        super().__init__(window, f"Slot {slot + 1}", panel, scrim=False)
        self.work, self.slot, self.at = work, slot, at      # at: a function giving the right end of the slot in the window
        s = work.settings
        panel.head = f"Slot {slot + 1}"
        self.use = Toggle("Use this pen")
        self.use.set(s.on[slot])
        self.use.setEnabled(sum(s.on) > 1 or not s.on[slot])        # one pen has to stay on
        self.use.changed.connect(lambda on: work.set(on=[on if i == slot else o for i, o in enumerate(s.on)]))
        self.list = PenChoices("Pen in this slot", s, slot)
        self.list.changed.connect(self._choose)
        self.link = Link("Edit pens…")
        self.link.clicked.connect(lambda: (self.close_it(), self.edit.emit()))
        self.scroll = Scroll(self.list)
        for w in (self.use, self.scroll, self.link):
            w.setParent(panel)

    def _choose(self, i):
        s, slots = self.work.settings, list(self.work.settings.slots)
        new = s.library[i].id
        if new in slots:
            slots[slots.index(new)] = slots[self.slot]
        slots[self.slot] = new
        self.work.set(slots=slots)
        self.close_it()

    def arrange(self):
        (x, y), room = self.at(), self.parentWidget().rect()
        rows = min(36 * len(self.list.options), max(108, room.height() - 200))
        h = 16 + 26 + 8 + 36 + 17 + rows + 8 + 36 + 12
        x, y = min(x + 12, room.right() + 1 - 296), min(max(room.y() + 8, y - h // 2), room.bottom() + 1 - h - 8)
        self.panel.setGeometry(round(x), round(y), 288, h)
        self.use.setGeometry(16, 50, 256, 36)
        self.scroll.setGeometry(8, 103, 272, rows)
        self.link.setGeometry(16, 111 + rows, self.link.sizeHint().width(), 36)


class SlotCard(QWidget):
    head = ""

    def paintEvent(self, _):
        t = theme.now
        with painting(self) as p:
            box(p, 0, 0, self.width(), self.height(), t.surface, 8, t.edge)
            write(p, self.head, 16, 16, 200, 26, t.ink, 20, 600)
            p.fillRect(16, 94, self.width() - 32, 1, t.rule)
