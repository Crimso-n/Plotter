"""The four steps: what is in the left column on each, and the player under the sheet."""
from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QFontMetricsF
from PySide6.QtWidgets import QApplication, QWidget

from ..core.settings import CHOICES
from ..core.sheet import PAPERS
from ..link import usb
from . import sources, theme
from .controls import (NONE, Key, Link, Order, PlayKey, Progress, Rail, Readout, Row, Scroll, Segments, Stack, Tabs, Text, Titled, Toggle, glue)
from .theme import box, either, font, icon, painting, write
from .work import clock, metres


class Note(QWidget):
    """An icon with a title and a sentence; with something to click below them if needed."""
    bleed = NONE

    def __init__(self, icon, title="", text="", fault=False, tail=None):
        super().__init__()
        self.title, self.text = Text("", "label"), Text("", "small")
        self.tail = tail
        for w in (self.title, self.text, tail):
            if w:
                w.setParent(self)
        self.say(icon, title, text, fault)

    def say(self, icon, title, text, fault=False):
        self.icon, self.fault = icon, fault
        self.title.colour, self.text.colour = "fault" if fault else "ink", "ink" if fault else "muted"
        for w, words in ((self.title, title), (self.text, text)):
            w.setText(words)
            w.setVisible(bool(words))
            w.restyle()
        self.updateGeometry()
        self.update()

    def _run(self, width, place):
        y, w = 2, width - 36
        for part, gap in ((self.title, 0), (self.text, 4 if self.fault and self.title.text() else 0), (self.tail, 12)):
            if part is None or part.isHidden():
                continue
            h = part.heightForWidth(w) if part.hasHeightForWidth() else part.sizeHint().height()
            y += gap
            if place:
                part.setGeometry(36, y - (part.bleed[1] if part.bleed else 0), min(w, part.sizeHint().width()) if part is self.tail else w, h)
            y += h
        return max(24, y)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return self._run(w, False)

    def sizeHint(self):
        return QSize(272, self._run(272, False))

    def resizeEvent(self, _):
        self._run(self.width(), True)

    def event(self, e):
        if e.type() == e.Type.LayoutRequest:
            self._run(self.width(), True)
            self.updateGeometry()
        return super().event(e)

    def paintEvent(self, _):
        with painting(self) as p:
            icon(p, self.icon, 0, 0, theme.now.fault if self.fault else theme.now.ink, 24)


class Page(QWidget):
    """One step. mid: the part of the column that may scroll; foot: what always stays at the bottom; strip: under the sheet."""
    go = Signal(int)                        # to another step

    def __init__(self, work):
        super().__init__()
        self.hide()
        self.work = work
        self.mid, self.foot = Stack(side=24, top=8, bottom=8), Stack(side=24, top=1)
        self.scroll = Scroll(self.mid)
        self.strip = None

    def enter(self):
        """It is shown now."""

    def refresh(self):
        """Something it shows is different."""


# ---------- 1: Image

class ImagePage(Page):
    ask_file = Signal(str, str)             # title of the dialog, kinds of files
    SOURCES = (("picture", "Picture", "picture"), ("text", "Text", "text"), ("model", "3D", "cube"), ("map", "Map", "route"), ("shapes", "Shapes", "shapes"))

    def __init__(self, work):
        super().__init__(work)
        m = self.mid
        m.add(Text("Choose what to draw", "head"))
        self.tabs = m.add(Tabs("What to draw", [(n, i) for _, n, i in self.SOURCES]), 12)
        self.tabs.changed.connect(self._source)
        self.alert = m.add(Note("warn", fault=True), 24)
        self.alert.hide()
        self.choices = {source: part(work, self.ask_file.emit) for source, part in sources.IMAGE.items()}
        for choice in self.choices.values():
            choice.put(m)
            if hasattr(choice, "thumbs"):
                choice.thumbs.changed.connect(lambda: self.say(""))
        # the paper
        m.add(Text("Paper", "label"), 24)
        self.size = Segments("Paper size", list(PAPERS), pad=6)
        self.way = Segments("Direction", ["Landscape", "Portrait"], icons=["landscape", "portrait"], pad=8)
        m.add(Row(self.size, self.way, gap=8, share=[1, 0]), 8)
        self.turn = m.add(Segments("Which way the sheet lies", ["Top to the right", "Top to the left"], pad=6), 8)
        self.fit = m.add(Segments("Picture on the paper", ["Fill the sheet", "Fit inside"]), 8)
        self.size.changed.connect(lambda i: work.set(paper=list(PAPERS)[i]))
        self.way.changed.connect(lambda i: work.set(portrait=bool(i)))
        self.turn.changed.connect(lambda i: work.set(turn=CHOICES["turn"][i]))
        self.fit.changed.connect(lambda i: work.set_style(fit=bool(i)))
        self.next = self.foot.add(Key("Next: Style", "main"))
        self.next.clicked.connect(lambda: self.go.emit(1))

    def _source(self, i):
        self.say("")
        self.work.show_source(self.SOURCES[i][0])

    def ask(self):
        """Ask for a file of the kind that is on this tab."""
        self.ask_file.emit(*self.choices[self.work.source].FILES)

    def say(self, trouble):
        """Why a file could not be opened, or nothing."""
        self.alert.say("warn", "", trouble, True)
        self.alert.setVisible(bool(trouble))
        self.mid.place()

    def refresh(self):
        w, s = self.work, self.work.settings
        self.tabs.choose([k for k, _, _ in self.SOURCES].index(w.source))
        for source, choice in self.choices.items():
            choice.show(source == w.source)
        self.size.choose(list(PAPERS).index(s.paper))
        self.way.choose(int(s.portrait))
        self.turn.choose(CHOICES["turn"].index(s.turn))
        self.turn.setVisible(s.portrait)
        self.fit.choose(int(w.style.fit))
        self.fit.setVisible(w.source == "picture" and w.style.mode != "notes")
        self.next.setEnabled(w.something)
        self.mid.place()


# ---------- 2: Style

class StylePage(Page):
    def __init__(self, work):
        super().__init__(work)
        m, self.more, self.source = self.mid, False, ""
        self.back = m.add(Link("", "back", False), fit=True)
        self.back.clicked.connect(lambda: self._show_more(False))
        self.head = m.add(Text("", "head"), 4)
        self.alert = m.add(Note("warn", fault=True), 16)
        self.choices = {source: part(work) for source, part in sources.STYLE.items()}
        for choice in self.choices.values():
            choice.put(m)
        self.options = m.add(Link("More options"), 8, True)
        self.options.clicked.connect(lambda: self._show_more(True))
        for choice in self.choices.values():
            choice.put(m, True)
        self.time = self.foot.add(Readout())
        self.next = self.foot.add(Key("Next: Preview", "main"), 12)
        self.next.clicked.connect(lambda: self.go.emit(2))

    def _show_more(self, on):
        self.more = on
        self.refresh()
        self.scroll.verticalScrollBar().setValue(0)
        (self.back if on else self.options).setFocus(Qt.FocusReason.OtherFocusReason)

    def refresh(self):
        source, choice = self.work.source, self.choices[self.work.source]
        if source != self.source:
            self.source, self.more = source, False
        for c in self.choices.values():
            c.show(c is choice, self.more)
        self.back.setText(choice.BACK)
        self.back.setVisible(self.more)
        self.options.setVisible(choice.further and not self.more)
        self.head.setText(choice.name() if self.more else choice.HEAD)
        self.show_drawing()
        self.mid.place()

    def show_drawing(self):
        """What there is to say about the finished drawing."""
        w = self.work
        trouble = w.trouble or ("" if w.busy or w.gripped or w.usable or not w.something else
                                f"There’s nothing to draw. {self.choices[w.source].NOTHING}")
        self.alert.say("warn", "", trouble, True)
        self.alert.setVisible(bool(trouble))
        read_time(self.time, w)
        self.next.setEnabled(w.usable and not w.busy)


def read_time(readout, work, words="to draw"):
    if work.usable:
        readout.say(clock(work.drawing.program.seconds), "working it out…" if work.busy else words, busy=work.busy)
    else:
        readout.say("", "Working it out…" if work.busy else "")


# ---------- 3: Preview

class Listing(QWidget):
    """The G-code around the pen. The wheel goes on or back, a click goes to that line."""
    bleed = NONE
    picked = Signal(int)
    ROWS, HIGH = 8, 24

    def __init__(self):
        super().__init__()
        self.lines, self.at, self._wheel = [], 0, 0
        self.setAccessibleName("G-code")

    def show_line(self, lines, at):
        if at != self.at or lines is not self.lines:
            self.lines, self.at = lines, at
            self.setAccessibleDescription(f"Line {at + 1}: {lines[at]}" if lines else "")
            self.update()

    def _top(self):
        return max(0, min(self.at - 3, len(self.lines) - self.ROWS))

    def sizeHint(self):
        return QSize(272, self.ROWS * self.HIGH + 16)

    def mousePressEvent(self, e):
        n = self._top() + int((e.position().y() - 8) // self.HIGH)
        if 0 <= n < len(self.lines):
            self.picked.emit(n)

    def wheelEvent(self, e):
        self._wheel += e.angleDelta().y()
        steps, self._wheel = int(self._wheel / 40), self._wheel - int(self._wheel / 40) * 40
        if steps and self.lines:
            self.picked.emit(min(len(self.lines) - 1, max(0, self.at - steps)))
        e.accept()

    def paintEvent(self, _):
        t, w, top = theme.now, self.width(), self._top()
        room = 12 + QFontMetricsF(font(13, 600, True)).horizontalAdvance(str(len(self.lines)))
        with painting(self) as p:
            box(p, 0, 0, w, self.height(), t.recess)
            for i, text in enumerate(self.lines[top:top + self.ROWS]):
                y, here = 8 + i * self.HIGH, top + i == self.at
                if here:
                    p.fillRect(0, y, 3, self.HIGH, t.blue)
                look = (t.ink if here else t.muted, 13, 600 if here else 400)
                write(p, str(top + i + 1), 0, y, room, self.HIGH, *look, "right", True)
                write(p, text, room + 12, y, w - room - 24, self.HIGH, *look, even=True)


class Player(QWidget):
    """Plays the drawing on the sheet. It goes through any drawing in about 40 seconds, but shows each change of pens long enough to see."""
    WHOLE, NARROW = 40, 440                 # NARROW: px; with less there is no room for the speeds
    moved, started = Signal(), Signal()     # started: or stopped

    def __init__(self, work):
        super().__init__()
        self.work, self.t, self.playing = work, 0.0, False
        self.key, self.rail = PlayKey(), Rail("Place in the drawing", 10000)
        self.speeds = CHOICES["play_speed"]
        self.speed = Segments("Playback speed", [f"{s}×" for s in self.speeds], pad=8)
        self.words = Times()
        for w in (self.key, self.rail, self.words, self.speed):
            w.setParent(self)
        self.rail.setPageStep(500)
        self.rail.setSingleStep(50)
        self.key.clicked.connect(self.toggle)
        self.rail.valueChanged.connect(self._dragged)
        self.speed.changed.connect(lambda i: work.set(play_speed=self.speeds[i]))
        self._quiet = False

    @property
    def whole(self):
        return self.work.drawing.program.seconds if self.work.drawing else 1.0

    def resizeEvent(self, _):
        w, wide = self.width(), self.speed.sizeHint().width()
        self.words.short = False
        self.speed.setVisible(w >= self.NARROW)
        if w < self.NARROW:
            self.key.setGeometry(0, 0, 44, 48)
            self.words.setGeometry(w - self.words.sizeHint().width(), 0, self.words.sizeHint().width(), 18)
            return self.rail.setGeometry(60, 18, w - 60, 30)
        self.words.short = w - wide - self.words.sizeHint().width() - 92 < 130         # the rail needs the room more
        words = self.words.sizeHint().width()
        self.key.setGeometry(0, 0, 44, 48)
        self.speed.setGeometry(w - wide, 6, wide, 36)
        self.words.setGeometry(w - wide - 16 - words, 15, words, 18)
        self.rail.setGeometry(60, 12, w - wide - words - 92, 30)

    def refresh(self):
        self.speed.choose(self.speeds.index(self.work.settings.play_speed))

    def toggle(self):
        if not self.playing and self.t >= self.whole:
            self.t = 0.0
        self.play(not self.playing)

    def play(self, on):
        self.playing = on
        self.key.show_playing(on)
        self.started.emit()

    def go(self, seconds):
        self.t = min(self.whole, max(0.0, seconds))
        self._quiet = True
        self.rail.setValue(round(self.t / self.whole * 10000))
        self._quiet = False
        a, b = clock(self.t), clock(self.whole)
        self.words.say(a, b)
        self.rail.setAccessibleDescription(f"{a} of {b}")
        self.moved.emit()

    def _dragged(self, v):
        if not self._quiet:
            self.go(v / 10000 * self.whole)

    def tick(self, dt):
        """Another dt seconds have passed."""
        if self.playing and self.work.drawing:
            g, speed = self.work.drawing.program, self.work.settings.play_speed
            fast = max(1.0, self.whole / self.WHOLE) * speed
            if g.position(self.t)[3] == 2:                  # swapping pens
                fast = min(fast, 8.0 * speed)
            self.go(self.t + dt * fast)
            if self.t >= self.whole:
                self.play(False)


class Times(QWidget):
    """24 min of 1 h 28 min"""

    def __init__(self):
        super().__init__()
        self.now, self.whole, self.short = "", "", False    # short: only the first time

    @property
    def rest(self):
        return "" if self.short else glue(f" of {self.whole}")

    def say(self, now, whole):
        if (glue(now), glue(whole)) != (self.now, self.whole):
            wide = self.sizeHint().width()
            self.now, self.whole = glue(now), glue(whole)
            if self.sizeHint().width() != wide and self.parentWidget():
                self.parentWidget().resizeEvent(None)
            self.update()

    def _wide(self):
        """Room for the longest time, so nothing beside it moves while the numbers run."""
        longest = max((self.now, self.whole), key=len)
        return QFontMetricsF(font(13, 500, True)).horizontalAdvance(longest.translate(str.maketrans("123456789", "000000000")))

    def sizeHint(self):
        return QSize(round(self._wide() + QFontMetricsF(font(13, 400, True)).horizontalAdvance(self.rest)) + 2, 18)

    def paintEvent(self, _):
        with painting(self) as p:
            a = self._wide()
            write(p, self.now, 0, 0, a, 18, theme.now.ink, 13, 500, "right", True)
            write(p, self.rest, a, 0, self.width() - a, 18, theme.now.muted, 13, 400, even=True)


class PreviewPage(Page):
    def __init__(self, work):
        super().__init__(work)
        m = self.mid
        m.add(Text("Watch it draw", "head"))
        self.order = m.add(Order(), 8)
        self.total = m.add(Text(), 8)
        self.travel = m.add(Toggle("Show pen-up moves"), 24)
        self.travel.changed.connect(lambda on: work.set(show_travel=on))
        self.code = m.add(Toggle("Show the G-code"), 8)
        self.code.changed.connect(lambda on: self.refresh())
        self.listing = m.add(Listing(), 8)
        self.listing.picked.connect(self._line)
        self.copy = m.add(Link("Copy all of it"), 4, True)
        self.copy.clicked.connect(self._copy)
        self.speeds = CHOICES["play_speed"]
        self.speed = Segments("Playback speed", [f"{s}×" for s in self.speeds])         # where the player has no room for it
        self.speed.changed.connect(lambda i: work.set(play_speed=self.speeds[i]))
        self.pace = m.add(Titled("Playback speed", self.speed), 16)
        self.time = self.foot.add(Readout())
        self.next = self.foot.add(Key("Next: Plot", "main"), 12)
        self.next.clicked.connect(lambda: self.go.emit(3))
        self.strip = self.player = Player(work)
        self.player.moved.connect(self._moved)
        self._seen = None

    def enter(self):
        if self._seen is not self.work.drawing:
            self._seen = self.work.drawing
            self.player.go(0)
            self.player.play(self.work.settings.autoplay)
        else:
            self.player.go(self.player.t)

    def refresh(self):
        w, d = self.work, self.work.drawing
        self.travel.set(w.settings.show_travel)
        self.speed.choose(self.speeds.index(w.settings.play_speed))
        self.pace.setVisible(self.player.width() < Player.NARROW)
        self.listing.setVisible(self.code.isChecked())
        self.copy.setVisible(self.code.isChecked() and not theme.touch)         # it is more than a phone can copy at once
        read_time(self.time, w)
        self.player.refresh()
        self.next.setEnabled(w.usable and not w.busy)
        if d:
            g = d.program
            self.total.setText(f"{metres(sum(g.drawn))} of lines, and {metres(g.travel)} with the pen up.")
            if self.isVisibleTo(self.parentWidget()) or self.player.isVisible():
                self.enter()
        self.mid.place()

    def _moved(self):
        d = self.work.drawing
        if d:
            self.order.show_pens(*self.work.order(d, self.player.t))
            if self.code.isChecked():
                self.listing.show_line(d.program.lines, d.program.line_at(self.player.t))

    def _line(self, n):
        g = self.work.drawing.program
        self.player.play(False)
        self.player.go(g.time_of_line(n) if n else 0)
        self.listing.show_line(g.lines, n)                  # many lines take no time: say which one of them

    def _copy(self):
        QApplication.clipboard().setText(self.work.drawing.program.text())
        self.copy.setText("Copied")
        QTimer.singleShot(1500, lambda: self.copy.setText("Copy all of it"))


# ---------- 4: Plot

class PlotPage(Page):
    ask_save, ask_stop, ask_port, look_again, new = Signal(), Signal(), Signal(), Signal(), Signal()

    def __init__(self, work):
        super().__init__(work)
        m, f = self.mid, self.foot
        self.found, self.other = True, ""   # whether the port is there, or another one that looks like the plotter
        self.head = m.add(Text("", "head"))
        # getting ready
        self.again, self.choose = Key("Try again", "main"), Link("Choose a port")
        self.again.tall = 36
        self.again.clicked.connect(self._retry)
        self.choose.clicked.connect(self.ask_port)
        self.port = m.add(Note("usb", tail=Row(self.again, self.choose, gap=16, share=[0, 0])), 16)
        self.paper, self.pens = m.add(Note("sheet"), 16), m.add(Note("pen"), 16)
        self.save = m.add(Link("Save the G-code instead…"), 24, True)
        self.save.clicked.connect(self.ask_save)
        # drawing
        self.order = m.add(Order(), 8)
        self.note = m.add(Text(), 8)
        self.repeat = m.add(Link("Plot it again"), 24, True)
        self.repeat.clicked.connect(self.start)
        self.time = f.add(Readout())
        self.bar = f.add(Progress("How much is drawn"), 12)
        self.begin = f.add(Key("Start plotting", "main"), 12)
        self.begin.clicked.connect(self.start)
        self.pause, self.resume, self.stop = Key("Pause", big=True), Key("Resume", "main"), Key("Stop", "fault", big=True)
        self.keys = f.add(Row(self.pause, self.resume, self.stop), 16)
        self.pause.clicked.connect(lambda: work.job.pause())
        self.resume.clicked.connect(lambda: work.job.resume())
        self.stop.clicked.connect(self.ask_stop)
        self.fresh = f.add(Key("New drawing", "main"), 12)
        self.fresh.clicked.connect(self.new)

    @property
    def state(self):
        w = self.work
        return w.job.state if w.running or (w.job and w.job.state == "done") else "ready"

    def start(self):
        self.work.start()

    def _retry(self):
        w, there = self.work, self.found
        w.problem = None
        if there:
            self.start()
        elif self.other:
            w.set(port=self.other)
            self.look_again.emit()
        else:
            self.look_again.emit()
            self.refresh()

    def saved(self):
        self.save.setText("Saved")
        QTimer.singleShot(1500, lambda: self.save.setText("Save the G-code instead…"))

    def refresh(self):
        w, state = self.work, self.state
        ready, done = state == "ready", state == "done"
        run = not ready and not done
        for part, on in ((self.port, ready), (self.paper, ready), (self.pens, ready), (self.save, ready), (self.order, not ready), (self.note, not ready),
                         (self.repeat, done), (self.bar, run), (self.begin, ready), (self.keys, run), (self.fresh, done)):
            part.setVisible(on)
        if ready:
            self._ready()
        elif done:
            self.head.setText("Your drawing is finished")
            self.note.setText("The pens are back in the rack and the motors are off.")
            self.order.show_pens(*w.order(w.plotted))
            self.time.say(clock(w.plotted.program.seconds), "in total")
            more = w.source == "text" and w.page < w.pages - 1
            self.fresh.setText(f"Next: page {w.page + 2}" if more else "New drawing")
        else:
            wired = w.settings.link == "usb"
            head, note = {
                "connecting": ("Plotting", "Waiting for the plotter to answer."),
                "copying": ("Copying to the plotter", "Then it draws by itself."),
                "drawing": ("Plotting", either("Keep this window open", "Leave the cable in") + " until it’s done." if wired else
                            "The plotter draws by itself, so you can close " + either("this window.", "the app.")),
                "pausing": ("Pausing", "It finishes the last few moves first."),
                "paused": ("Paused", "The pen is up and nothing moves."),
                "lost": ("Plotting", "No answer over Wi-Fi right now. The plotter goes on by itself; this keeps trying."),
                "stopping": ("Stopping", "The pen goes up and the motors stop."),
            }[state]
            self.head.setText(head)
            self.note.setText(note)
            still = state in ("pausing", "paused")
            self.pause.setVisible(not still)
            self.resume.setVisible(still)
            self.pause.setEnabled(state == "drawing")
            self.resume.setEnabled(state == "paused")
            self.stop.setEnabled(state != "stopping")
            self.keys.resizeEvent(None)
            self.follow()
        self.mid.place()
        self.foot.place()

    def follow(self):
        """Where the plotter is now."""
        w = self.work
        g, t, known = w.plotted.program, w.follow.t, getattr(w.job, "known", True)
        if w.job.state == "copying":
            part = w.job.progress
            self.time.say(f"{part * 100:.0f} %", "copied")
        elif known:
            part = t / g.seconds
            self.time.say(clock(g.seconds - t), "left", f"{part * 100:.0f} %")
        else:                               # another program sent this drawing: only its share is known
            part = w.job.part
            self.time.say(f"{part * 100:.0f} %", "is done")
        self.order.show_pens(*w.order(w.plotted, t if known else 0))
        self.bar.setValue(round(part * 1000))

    def _ready(self):
        w, s = self.work, self.work.settings
        self.head.setText("Get the plotter ready")
        wired, bad = s.link == "usb", w.problem
        if bad:
            self.port.say("warn", bad.title, bad.text, True)
        elif wired and not self.found:
            self.port.say("warn", *(("No plotter found", "Put its USB cable into this phone and switch the plotter on.") if not usb.system.NAMED else
                                    (f"No plotter on {s.port}", f"It is on {self.other} now." if self.other else
                                     "Check the cable and the power. Close Pronterface or Arduino if it’s open.")), True)
        elif wired:
            self.port.say("usb", "Plotter found", f"USB cable on {s.port}" if usb.system.NAMED else "On the USB cable")
        else:
            self.port.say("wifi", "Over Wi-Fi", f"The plotter at {s.host}")
        trouble = bool(bad) or (wired and not self.found)
        self.port.tail.setVisible(trouble)
        self.again.setText(f"Use {self.other}" if self.other and not self.found and not bad else "Try again")
        self.choose.setText("Change the address" if not wired else "Choose a port" if usb.system.NAMED else "Change the connection")
        sheet = s.sheet()
        at = "" if s.paper == "A3" else f"In the {s.y_switch} left corner"
        side = f"{'Landscape' if not at else 'landscape'}, {sheet.bed_w} × {sheet.bed_h} mm" if not s.portrait else \
            f"{'On' if not at else 'on'} its side, with the top to the {'right' if s.turn == 'cw' else 'left'}"
        self.paper.say("sheet", f"Lay down {s.paper} paper", ", ".join(filter(None, (at, side))))
        rack, d = s.rack(), w.drawing
        used = [q for q in range(4) if d and d.program.drawn[q] > 0]
        if w.held >= 0:
            self.pens.say("pen", f"Put {rack.pens[w.held].name} back in slot {w.held + 1}", "It is still in the pen holder. Take it out by hand first.", True)
        else:
            self.pens.say("pen", "Put the pens in the rack" if len(used) != 1 else f"Put {rack.pens[used[0]].name} in slot {used[0] + 1}",
                          f"Slot 1 is the one at the {s.y_switch}")
        read_time(self.time, w)
        self.begin.setEnabled(w.usable and not w.busy and not trouble)
