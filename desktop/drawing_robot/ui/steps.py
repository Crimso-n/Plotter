"""The four steps: what is in the left column on each, and the player under the sheet."""
from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QFontMetricsF, QImage, QPalette, QPixmap
from PySide6.QtWidgets import QApplication, QPlainTextEdit, QWidget

from ..core.documents import DocumentError
from ..core.hand import GAP, SIZE
from ..core.picture import ASSETS, PictureError, samples
from ..core.settings import CHOICES
from ..core.sheet import PAPERS
from ..core.styles import DETAIL
from . import theme
from .controls import (NONE, Box, Button, IconKey, Key, Link, Order, PenDots, PlayKey, Progress, Rail, Readout, Row, Rows, Scroll, Segments, Slider, Stack,
                       Tabs, Text, Thumbs, Toggle, glue)
from .theme import box, font, icon, painting, write
from .work import clock, metres

LOOKS = ASSETS / "looks"
PICTURES = "Pictures (*.jpg *.jpeg *.png *.webp *.gif *.bmp *.tif *.tiff)"
STYLES = (("contour", "Contour", "Outlines, filled with lines"), ("line", "Line art", "Follows each drawn line once"),
          ("notes", "Notes", "For a photo of a written page"), ("pixel", "Pixel", "Squares filled with lines"), ("circles", "Circles", "Dots made of spirals"))
FONTS = (("cursive", "Cursive", "Joined letters"), ("print", "Print", "Separate letters"))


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

class Typing(QPlainTextEdit):
    """A field for a page of text."""
    bleed = NONE

    def __init__(self, name):
        super().__init__()
        self.setAccessibleName(name)
        self.setFrameShape(QPlainTextEdit.Shape.NoFrame)
        self.setFont(font(13, 400))
        self.setTabChangesFocus(True)
        self.document().setDocumentMargin(0)
        self.restyle()

    def restyle(self):
        pal = QPalette(self.palette())
        for role, colour in ((QPalette.ColorRole.Base, theme.now.surface), (QPalette.ColorRole.Text, theme.now.ink), (QPalette.ColorRole.Highlight, theme.now.blue),
                             (QPalette.ColorRole.HighlightedText, theme.now.on_blue)):
            pal.setColor(role, colour)
        self.setPalette(pal)
        self.verticalScrollBar().setStyleSheet(theme.sheet(theme.BAR))


class Paper(QWidget):
    """The frame around Typing."""
    bleed = NONE

    def __init__(self, inner, high):
        super().__init__()
        self.inner, self.high = inner, high
        inner.setParent(self)
        inner.ring = self

    def sizeHint(self):
        return QSize(272, self.high)

    def resizeEvent(self, _):
        self.inner.setGeometry(12, 8, self.width() - 16, self.height() - 16)

    def paintEvent(self, _):
        with painting(self) as p:
            box(p, 0, 0, self.width(), self.height(), theme.now.surface, 4, theme.now.edge)


def thumb(picture):
    """A small picture for the samples, sharp on any screen."""
    im, part = picture.on_paper(62, 44, False)
    from PIL import Image
    im = im.resize((248, 176), Image.Resampling.HAMMING, box=part)
    return QPixmap.fromImage(QImage(im.tobytes(), 248, 176, 744, QImage.Format.Format_RGB888).copy())


class ImagePage(Page):
    ask_file = Signal(str, str)             # title of the dialog, kinds of files
    SOURCES = (("picture", "Picture", "picture"), ("text", "Text", "text"))

    def __init__(self, work):
        super().__init__(work)
        m = self.mid
        m.add(Text("Choose what to draw", "head"))
        self.tabs = m.add(Tabs("What to draw", [(n, i) for _, n, i in self.SOURCES]), 12)
        self.tabs.changed.connect(lambda i: work.show_source(self.SOURCES[i][0]))
        self.alert = m.add(Note("warn", fault=True), 24)
        self.alert.hide()
        # a picture
        open_it = m.add(Key("Open a picture…", icon="open"), 24)
        open_it.clicked.connect(self.ask_picture)
        hint = m.add(Text("Or drop one on the sheet."), 8)
        label = m.add(Text("Samples", "label"), 24)
        self.thumbs = m.add(Thumbs("Samples", [(p.name, thumb(p)) for p in samples()]), 8)
        self.thumbs.changed.connect(self._sample)
        # text
        doc = m.add(Key("Open a Word or text file…", icon="open"), 24)
        doc.clicked.connect(self.ask_text)
        typed = m.add(Text("Or type it here", "label"), 24)
        self.typing = Typing("The text to write")
        paper = m.add(Paper(self.typing, 190), 8)
        self.typing.textChanged.connect(self._typed)
        self._late = QTimer(self, singleShot=True, interval=200)
        self._late.timeout.connect(lambda: work.type(self.typing.toPlainText()))
        help_ = m.add(Text("Start a line with # for a heading, or with 1. or - for a list."), 8)
        self.parts = {"picture": (open_it, hint, label, self.thumbs), "text": (doc, typed, paper, help_)}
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

    def ask_picture(self):
        self.ask_file.emit("Open a picture", PICTURES)

    def ask_text(self):
        self.ask_file.emit("Open a Word or text file", "Text (*.docx *.txt *.md)")

    def _sample(self, i):
        self.say("")
        self.work.show_sample(i)

    def _typed(self):
        if self.typing.toPlainText() != self.work.text:
            self._late.start()

    def say(self, trouble):
        """Why a file could not be opened, or nothing."""
        self.alert.say("warn", "", trouble, True)
        self.alert.setVisible(bool(trouble))
        self.mid.place()

    def refresh(self):
        w, s = self.work, self.work.settings
        self.tabs.choose([k for k, _, _ in self.SOURCES].index(w.source))
        for source, parts in self.parts.items():
            for p in parts:
                p.setVisible(source == w.source)
        self.thumbs.choose(w.sample)
        if w.text != self.typing.toPlainText() and not self._late.isActive():
            self.typing.setPlainText(w.text)
        self.size.choose(list(PAPERS).index(s.paper))
        self.way.choose(int(s.portrait))
        self.turn.choose(CHOICES["turn"].index(s.turn))
        self.turn.setVisible(s.portrait)
        self.fit.choose(int(w.style.fit))
        self.fit.setVisible(w.source == "picture" and w.style.mode != "notes")
        self.next.setEnabled(w.something)
        self.mid.place()


# ---------- 2: Style

class Pager(QWidget):
    """Which page of a longer text is shown."""
    bleed = (8, 0, 8, 0)
    changed = Signal(int)

    def __init__(self):
        super().__init__()
        self.at, self.of = 0, 1
        self.back, self.next = IconKey("back", "Page before"), IconKey("back", "Next page")
        self.next.icon = "next"
        for k, way in ((self.back, -1), (self.next, 1)):
            k.setParent(self)
            k.clicked.connect(lambda _=False, way=way: self.changed.emit(self.at + way))

    def show_at(self, at, of):
        self.at, self.of = at, of
        self.back.setEnabled(at > 0)
        self.next.setEnabled(at < of - 1)
        self.setAccessibleName(f"Page {at + 1} of {of}")
        self.update()

    def sizeHint(self):
        return QSize(288, 36)

    def resizeEvent(self, _):
        self.back.move(self.width() - 72, 0)
        self.next.move(self.width() - 36, 0)

    def paintEvent(self, _):
        with painting(self) as p:
            write(p, f"Page {self.at + 1} of {self.of}", 8, 0, 160, 36, theme.now.ink, even=True)


class StylePage(Page):
    def __init__(self, work):
        super().__init__(work)
        m, self.more = self.mid, False
        self.back = m.add(Link("All styles", "back", False), fit=True)
        self.back.clicked.connect(lambda: self._show_more(False))
        self.head = m.add(Text("", "head"), 4)
        self.alert = m.add(Note("warn", fault=True), 16)
        self.styles = m.add(Rows("Drawing style", [(n, d, LOOKS / f"{k}.png") for k, n, d in STYLES]), 7)
        self.styles.changed.connect(lambda i: work.set_style(mode=STYLES[i][0]))
        self.colours = m.add(Segments("Colours", ["All pens", "One pen"]), 19)
        self.colours.changed.connect(lambda i: work.set_style(colour=not i))
        self.pen = m.add(PenDots(), 12)
        self.pen.changed.connect(lambda i: work.set_style(pen=i))
        self.detail = m.add(Slider("Smallest detail", 0, 1, 1, self._detail), 16)
        self.detail.changed.connect(work.set_detail)
        self.options = m.add(Link("More options"), 8, True)
        self.options.clicked.connect(lambda: self._show_more(True))
        # more options
        percent = lambda v: f"{v:.0f} %"
        self.contrast = m.add(Slider("Contrast", 0, 150, 10, percent, 15), 24)
        self.contrast.changed.connect(lambda v: work.set_style(contrast=v / 100))
        self.ink = m.add(Slider("Ink", 50, 150, 10, percent, 10), 24)
        self.ink.changed.connect(lambda v: work.set_style(ink=v / 100))
        self.outlines_name = m.add(Text("Outlines", "label"), 24)
        self.outlines = m.add(Segments("Outlines", ["Black", "Coloured"]), 8)
        self.outlines.changed.connect(lambda i: work.set_style(own_outlines=bool(i)))
        self.edges = m.add(Toggle("Edge lines", "Also draws faint edges"), 24)
        self.edges.changed.connect(lambda on: work.set_style(edges=on))
        # handwriting
        self.fonts = m.add(Rows("Handwriting", [(n, d, LOOKS / f"{k}.png") for k, n, d in FONTS]), 7)
        self.fonts.changed.connect(lambda i: work.set_hand(font=FONTS[i][0]))
        self.size = m.add(Slider("Letter size", *SIZE, 1, lambda v: f"{v:.0f} mm", 12), 19)
        self.size.changed.connect(lambda v: work.set_hand(size=v))
        self.gap = m.add(Slider("Line spacing", *GAP, .1, lambda v: f"{v:.1f}×", 16), 16)
        self.gap.changed.connect(lambda v: work.set_hand(gap=v))
        self.mess = m.add(Slider("Messiness", 0, 100, 10, percent, 10), 16)
        self.mess.changed.connect(lambda v: work.set_hand(mess=v / 100))
        self.ink_pen = m.add(PenDots(), 16)
        self.ink_pen.changed.connect(lambda i: work.set_style(pen=i))
        self.pager = m.add(Pager(), 8)
        self.pager.changed.connect(work.set_page)
        self.again = m.add(Key("New handwriting"), 24)
        self.again.clicked.connect(lambda: work.set_hand(seed=work.hand.seed + 1))
        self.again_help = m.add(Text("Writes the same text a little differently."), 8)
        self.parts = {
            "list": (self.styles, self.colours, self.pen, self.detail, self.options),
            "more": (self.back, self.contrast, self.ink, self.outlines_name, self.outlines, self.edges),
            "text": (self.fonts, self.size, self.gap, self.mess, self.ink_pen, self.pager, self.again, self.again_help)}
        self.time = self.foot.add(Readout())
        self.next = self.foot.add(Key("Next: Preview", "main"), 12)
        self.next.clicked.connect(lambda: self.go.emit(2))

    def _detail(self, v):
        mm = self.work.settings.sheet().w / max(1, v)
        return f"{mm:.1f} mm" if mm >= .95 else f"{mm:.2f} mm"

    def _show_more(self, on):
        self.more = on
        self.refresh()
        self.scroll.verticalScrollBar().setValue(0)
        (self.back if on else self.options).setFocus(Qt.FocusReason.OtherFocusReason)

    def refresh(self):
        w, style = self.work, self.work.style
        text = w.source != "picture"
        now = "text" if text else "more" if self.more else "list"
        for name, parts in self.parts.items():
            for p in parts:
                p.setVisible(name == now)
        self.head.setText("Choose the handwriting" if text else next(n for k, n, _ in STYLES if k == style.mode) if self.more else "Choose a style")
        pens, on = w.settings.rack().pens, w.settings.on
        pen = w.settings.rack().one(style.pen)
        if text:
            self.fonts.choose([k for k, _, _ in FONTS].index(w.hand.font))
            for slider, v in ((self.size, w.hand.size), (self.gap, w.hand.gap), (self.mess, w.hand.mess * 100)):
                slider.set(v)
            self.ink_pen.show_pens(pens, on, pen)
            self.pager.show_at(w.page, w.pages)
            self.pager.setVisible(w.pages > 1)
        else:
            alone = style.mode in ("line", "notes")         # these two always use one pen
            self.styles.choose([k for k, _, _ in STYLES].index(style.mode))
            self.colours.choose(int(not style.colour))
            self.pen.show_pens(pens, on, pen)
            low, high, _ = DETAIL[style.scale()]
            step = max(1, (high - low) // 36)
            self.detail.range(low, high, step, 9)
            self.detail.set(w.detail[style.scale()])
            self.contrast.set(style.contrast * 100)
            self.ink.set(style.ink * 100)
            self.outlines.choose(int(style.own_outlines))
            self.edges.set(style.edges)
            areas = style.mode == "contour" and style.colour
            if self.more:
                for p in (self.outlines_name, self.outlines, self.edges):
                    p.setVisible(areas)
                self.ink.setVisible(style.colour and not alone)
            else:
                self.colours.setVisible(not alone)
                self.pen.setVisible(alone or not style.colour)
        self.show_drawing()
        self.mid.place()

    def show_drawing(self):
        """What there is to say about the finished drawing."""
        w = self.work
        trouble = w.trouble or ("" if w.busy or w.usable or not w.something else
                                "There’s nothing to draw. " + ("Write something on the Image step." if w.source == "text" else
                                                              "The picture is blank or very faint: try more contrast or another style."))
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
    WHOLE = 40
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
        self.listing.setVisible(self.code.isChecked())
        self.copy.setVisible(self.code.isChecked())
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
            usb = w.settings.link == "usb"
            head, note = {
                "connecting": ("Plotting", "Waiting for the plotter to answer."),
                "copying": ("Copying to the plotter", "Then it draws by itself."),
                "drawing": ("Plotting", "Keep this window open until it’s done." if usb else "The plotter draws by itself, so you can close this window."),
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
        usb, bad = s.link == "usb", w.problem
        if bad:
            self.port.say("warn", bad.title, bad.text, True)
        elif usb and not self.found:
            self.port.say("warn", f"No plotter on {s.port}", f"It is on {self.other} now." if self.other else
                          "Check the cable and the power. Close Pronterface or Arduino if it’s open.", True)
        elif usb:
            self.port.say("usb", "Plotter found", f"USB cable on {s.port}")
        else:
            self.port.say("wifi", "Over Wi-Fi", f"The plotter at {s.host}")
        trouble = bool(bad) or (usb and not self.found)
        self.port.tail.setVisible(trouble)
        self.again.setText(f"Use {self.other}" if self.other and not self.found and not bad else "Try again")
        self.choose.setText("Choose a port" if usb else "Change the address")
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
