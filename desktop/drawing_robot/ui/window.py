"""The window: the column with the four steps on the left, the plotter on the right."""
import time
from pathlib import Path

from PySide6.QtCore import QByteArray, QStandardPaths, Qt, QTimer
from PySide6.QtGui import QIcon, QKeySequence, QPainter, QPixmap, QShortcut
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QFileDialog, QPlainTextEdit, QScrollArea, QWidget

from ..core.documents import DocumentError
from ..core.maps import MapError
from ..core.models import ModelError
from ..core.picture import PictureError
from ..link import awake, usb
from . import theme
from .controls import IconKey, Link, Select, Steps, focusable
from .files import local, name_of, store
from .overlay import Notice, Question, Ring
from .settings_view import SettingsView, SlotPanel
from .sheet_view import SheetView
from .steps import ImagePage, PlotPage, PreviewPage, StylePage
from .theme import either, painting, write

COLUMN = 320
SMALLEST = 880, 520
TURN = .7                                   # degrees a model turns for each mm it is dragged
EMPTY = {"picture": ("Drop a picture here", "or a Word file, a 3D model or a GPX route"), "text": ("Drop a Word file here", "or type on the left"),
         "model": ("Drop a 3D model here", "STL or OBJ"), "map": ("Drop a route here", "GPX, KML or TCX"), "shapes": ("Nothing here yet", "Add a shape on the left")}
TAP = {"picture": ("Tap to open a picture", "or pick a sample below"), "text": ("Tap to open a Word file", "or type below"),
       "model": ("Tap to open a 3D model", "STL or OBJ"), "map": ("Tap to open a route", "GPX, KML or TCX"), "shapes": ("Nothing here yet", "Add a shape below")}

ICON = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><rect width="16" height="16" rx="3" fill="#141516"/>
<path d="M2.5 11.5L6 5.5l2.5 4L11 6" fill="none" stroke="#fbfbf8" stroke-width="1.6"/><circle cx="12" cy="4.7" r="2" fill="#1f35ff"/></svg>"""


def icon():
    out, svg = QIcon(), QSvgRenderer(QByteArray(ICON.encode()))
    for size in (16, 20, 24, 32, 40, 48, 64, 128, 256):
        picture = QPixmap(size, size)
        picture.fill(Qt.GlobalColor.transparent)
        p = QPainter(picture)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        svg.render(p)
        p.end()
        out.addPixmap(picture)
    return out


class Percent(QWidget):
    """How much the sheet is enlarged."""

    def __init__(self):
        super().__init__()
        self.show_zoom(1)

    def show_zoom(self, zoom):
        self.text = f"{round(zoom * 100)}\u00a0%"
        self.setAccessibleName(f"Zoom {self.text}")
        self.update()

    def paintEvent(self, _):
        with painting(self) as p:
            write(p, self.text, 0, 0, self.width(), 36, theme.now.ink, align="centre", even=True)


class Window(QWidget):
    def __init__(self, work):
        super().__init__()
        self.work, self.at, self.over = work, 0, None
        self.keyboard = False               # whether a phone's keyboard is open; the window is shorter then
        self.setWindowTitle("Drawing Robot")
        if theme.touch:
            QApplication.setDoubleClickInterval(0)          # or Qt takes a swipe soon after a tap for one, and nothing scrolls
            QApplication.instance().focusWindowChanged.connect(self._keys_to)
        else:
            self.setMinimumSize(*SMALLEST)
        self.setAcceptDrops(True)
        place = QStandardPaths.StandardLocation
        self.folders = {"Pictures": place.PicturesLocation, "Text": place.DocumentsLocation, "3D models": place.DownloadLocation, "Routes": place.DownloadLocation}

        self.sheet = SheetView()
        self.sheet.slot_clicked.connect(self._slot)
        self.sheet.held.connect(work.grip)
        self.sheet.picked.connect(work.choose_shape)
        self.sheet.moved.connect(lambda x, y: work.set_shape(x=x, y=y))
        self.sheet.turned.connect(lambda x, y: work.turn_to((work.turn[0] + TURN * y, work.turn[1], work.turn[2] + TURN * x)))
        self.sheet.asked.connect(lambda: work.source != "shapes" and self.image.ask())
        self.less, self.percent, self.more = IconKey("minus", "Zoom out"), Percent(), IconKey("plus", "Zoom in")
        self.whole = Link("Fit", "fit", False)
        self.whole.setToolTip("Show the whole sheet")
        self.status, self.tune = Link("", "usb", False), Link("Settings", "tune", False)
        self.steps = Steps()
        self.pages = [ImagePage(work), StylePage(work), PreviewPage(work), PlotPage(work)]
        for w in (self.sheet, self.less, self.percent, self.more, self.whole, self.status, self.tune, self.steps):
            w.setParent(self)
        for p in self.pages:
            for w in filter(None, (p, p.scroll, p.foot, p.strip)):
                w.setParent(self)
                w.hide()
            p.scroll.more.connect(self.update)
            p.go.connect(self.go)
        self.image, self.style_, self.preview, self.plot = self.pages
        self.player = self.preview.player

        self.less.clicked.connect(lambda: self.sheet.zoom_step(-1))
        self.more.clicked.connect(lambda: self.sheet.zoom_step(1))
        self.whole.clicked.connect(lambda: self.sheet.zoom_to(1))
        self.sheet.zoomed.connect(self._zoomed)
        self.tune.clicked.connect(lambda: self.settings(-1 if self.narrow else 0))
        self.status.clicked.connect(lambda: self.settings())
        self.steps.chosen.connect(self.go)
        self.image.ask_file.connect(self._ask_file)
        self.image.choices["text"].typing.cursorPositionChanged.connect(lambda: self.keyboard and self._reveal(self.focusWidget()))
        way = QApplication.inputMethod()
        way.visibleChanged.connect(lambda: self.show_keyboard(way.isVisible()))
        self.player.moved.connect(self._played)
        self.player.started.connect(self._clock)
        self.plot.ask_save.connect(self.save)
        self.plot.ask_stop.connect(self.ask_stop)
        self.plot.ask_port.connect(lambda: self.settings())
        self.plot.look_again.connect(self._look)
        self.plot.new.connect(self._new)
        work.changed.connect(self._changed)
        work.traced.connect(self._changed)
        work.seen.connect(self._show_sheet)
        work.told.connect(self._told)

        self.beat = QTimer(self, timerType=Qt.TimerType.PreciseTimer)
        self.beat.timeout.connect(self._tick)
        self._last = 0.0
        self.second = QTimer(self, interval=1000)
        self.second.timeout.connect(self._look)
        self.second.start()
        self._looks = 0
        QShortcut(QKeySequence.StandardKey.Open, self, self._open_key)
        QShortcut(QKeySequence.StandardKey.Save, self, self._save_key)
        self.ring = Ring(self)
        self._zoomed(1)
        self._place_window()
        self.go(0)
        self._look()

    # ----- size and place

    def _place_window(self):
        if theme.touch:
            return                                          # it fills the screen by itself
        if self.work.settings.window and self.restoreGeometry(QByteArray.fromBase64(self.work.settings.window.encode())):
            return
        room = self.screen().availableGeometry()
        self.resize(min(1280, room.width() - 40), min(768, room.height() - 60))
        self.move(room.center() - self.rect().center())
        if room.width() < 1300 or room.height() < 800:
            self.setWindowState(Qt.WindowState.WindowMaximized)

    def resizeEvent(self, _):
        self.arrange()
        if self.over:
            for o in self.overs():
                o.resize(self.size())
        if self.keyboard:
            self._reveal(self.focusWidget())
        for s in self.findChildren(Select):
            if s.view().isVisible():
                s.showPopup()               # in its new place: there is more room once the phone's keyboard has gone

    def overs(self):
        return [o for o in self.children() if isinstance(o, QWidget) and hasattr(o, "close_it") and not o.isHidden()]

    def show_keyboard(self, is_open):
        if not theme.touch or is_open == self.keyboard:
            return
        self.keyboard, bar = is_open, self.pages[self.at].scroll.verticalScrollBar()
        if is_open:
            self._before = bar, bar.value()
        self.arrange()
        if is_open:
            self._reveal(self.focusWidget())
        else:
            self._before[0].setValue(self._before[1])       # the column goes back to where it was

    @property
    def narrow(self):
        """On a phone the sheet is above the column, not beside it."""
        return self.width() < 600

    def arrange(self):
        (self._above if self.narrow else self._beside)()

    def _above(self):
        """The steps, the sheet and the column under each other. The sheet has the same place on every step here too."""
        page, r = self.pages[self.at], self.rect()
        x, y, w, end = r.x(), r.y(), r.width(), r.bottom() + 1
        for part in (page.mid, page.foot):
            part.wide = w - 48
        self.steps.setGeometry(x + 24, y + 8, w - 48, 50)
        self.head = self.foot = y + 64
        for part in (self.sheet, self.tune, self.status, page.foot):
            part.setVisible(not self.keyboard)              # it leaves room for little more than what is typed
        if self.keyboard:
            self.whole.hide()
            return page.scroll.setGeometry(x, self.head, w, max(40, end - self.head))
        right = x + w - 24
        for link in (self.tune, self.status):
            size = link.sizeHint().width()
            link.setGeometry(right - size, self.head + 4, size, 36)
            right -= size + 20
        self.whole.setGeometry(x + 24, self.head + 4, self.whole.sizeHint().width(), 36)
        for part in (self.less, self.percent, self.more):
            part.hide()
        self.whole.setVisible(self.sheet.zoom > 1)
        rack, numbers = 34 / 420, 18 + 40                   # how far the rack reaches beyond the bed; room for the numbers on both sides
        bed = min((w - numbers) / (1 + rack), max(130, r.height() - 428) * 420 / 297)           # of a short screen the column keeps some too
        left, top = x + 18 + rack * bed + (w - numbers - (1 + rack) * bed) / 2, self.head + 44
        high = round(top + bed * 297 / 420 + 30) - self.head - 40
        self.sheet.setGeometry(0, self.head + 40, self.width(), high)
        self.sheet.set_frame(left, 4, bed)
        self.foot = self.head + 40 + high                   # where the column begins
        if page.strip:
            page.strip.setGeometry(x + 24, self.foot + 4, w - 48, 48)
            self.foot += 60
        foot = page.foot.sizeHint().height()
        page.foot.setGeometry(x, end - 16 - foot, w, foot)
        page.scroll.setGeometry(x, self.foot + 1, w, max(40, end - 16 - foot - 12 - self.foot - 1))

    def _beside(self):
        page, wide, high = self.pages[self.at], self.width() - COLUMN, self.height()
        for part in (page.mid, page.foot):
            part.wide = COLUMN - 48
        for part in (self.less, self.percent, self.more):
            part.show()
        self.steps.setGeometry(24, 24, 280, 50)
        foot = page.foot.sizeHint().height()
        page.foot.setGeometry(0, high - 24 - foot, COLUMN - 1, foot)
        page.scroll.setGeometry(0, 90, COLUMN - 1, max(40, high - 24 - foot - 16 - 90))
        # the plotter, in the middle of what is left
        room_w, room_h = wide - 72, high - 40
        box = max(200, min(room_w, (room_h - 115) * 1.6384))
        left, inset = 36 + (room_w - box) / 2, .146 * box
        top, end = 60, high - 79
        self.sheet.setGeometry(COLUMN, top, wide, end - top)
        self.sheet.set_box(left, (68 + high - 87) / 2 - box / 1.6384 / 2 - top, box)
        x = COLUMN + round(left + inset) - 8
        for w, size, gap in ((self.less, 36, 0), (self.percent, 48, 0), (self.more, 36, 0), (self.whole, self.whole.sizeHint().width(), 12)):
            w.setGeometry(x + gap, 16, size, 36)
            x += gap + size
        right = self.width() - 36
        for w in (self.tune, self.status):
            size = w.sizeHint().width()
            w.setGeometry(right - size, 16, size, 36)
            right -= size + 24
        self.whole.setVisible(x <= right)
        if page.strip:
            a, b = left + inset, left + .95 * box           # as wide as the paper, wider in a small window
            b2 = min(left + box, b + max(0, 480 - (b - a)))
            a = max(left, a - max(0, 480 - (b2 - a)))
            page.strip.setGeometry(COLUMN + round(a), high - 71, round(b2) - round(a), 48)

    def _keys_to(self, window):
        """Android says a little late that a list was touched. If the list has closed by then, the keys would go to a window that nobody sees."""
        if window and not window.isVisible() and self.isVisible():
            self.windowHandle().requestActivate()

    def event(self, e):
        if e.type() == e.Type.PlatformSurface and self.isVisible():
            return True                                     # a phone takes away what the window is painted on while it isn't seen, not the window
        if e.type() == e.Type.LayoutRequest:
            self.arrange()
        return super().event(e)

    def paintEvent(self, _):
        t, h, page = theme.now, self.height(), self.pages[self.at]
        with painting(self) as p:
            p.fillRect(self.rect(), t.ground)
            if self.narrow:
                w = self.width()
                p.fillRect(0, 0, w, self.head, t.surface)
                p.fillRect(0, self.head - 1, w, 1, t.rule)
                p.fillRect(0, self.foot, w, h - self.foot, t.surface)
                p.fillRect(0, self.foot, w, 1, t.rule)
                if page.scroll.hidden()[1]:
                    p.fillRect(0, page.scroll.geometry().bottom() + 1, w, 1, t.rule)
                return
            p.fillRect(0, 0, COLUMN - 1, h, t.surface)
            p.fillRect(COLUMN - 1, 0, 1, h, t.rule)
            above, below = page.scroll.hidden()             # a line where the column goes on
            if above:
                p.fillRect(0, page.scroll.y() - 1, COLUMN - 1, 1, t.rule)
            if below:
                p.fillRect(0, page.scroll.geometry().bottom() + 1, COLUMN - 1, 1, t.rule)

    # ----- steps

    @property
    def furthest(self):
        w = self.work
        return 0 if not w.something else 3 if w.usable else 1

    def go(self, i):
        if self.work.running and i != 3 or i > self.furthest and not self.work.running:
            return
        self.sheet.let_go()
        self.work.grip(False)
        old, self.at = self.pages[self.at], i
        page = self.pages[i]
        self.setFocus()                                     # so nothing that hides hands the focus on
        if old is not page:
            self.player.play(False)
            for w in filter(None, (old.scroll, old.foot, old.strip)):
                w.hide()
        page.scroll.verticalScrollBar().setValue(0)
        for w in filter(None, (page.scroll, page.foot, page.strip)):
            w.show()
        page.refresh()
        page.enter()
        if i == 3 and old is not page:
            self.work.attach()
            self._look()
            if self.work.settings.link == "usb":
                awake.before()
        self.arrange()
        self._changed()
        self.update()
        (self.player.key if i == 2 else self.steps.steps[i]).setFocus(Qt.FocusReason.OtherFocusReason)

    def _changed(self):
        """What is drawn or how is different: show it."""
        w = self.work
        if self.at > max(self.furthest, 3 if w.running or w.job else 0):
            return self.go(self.furthest)
        self.pages[self.at].refresh()
        self._bar()
        self._show_sheet()

    def _bar(self):
        """The step bar and the line at the top right."""
        w, s, usb_ = self.work, self.work.settings, self.work.settings.link == "usb"
        self.steps.show_at(self.at, 3 if w.running else self.furthest, 3 if w.running else 0)
        self.sheet.set_slots_open(not w.running)
        bad = False
        if w.running:
            text = ("Paused" if w.job.state == "paused" else "Drawing") + (" over Wi-Fi" if not usb_ else f" on {s.port}" if usb.system.NAMED else "")
        elif usb_:
            bad = not self.plot.found
            text = "Not connected" if bad else f"{s.port} ready" if usb.system.NAMED else "Connected"
        else:
            text = "Over Wi-Fi"
        look = text, "warn" if bad else "usb" if usb_ else "wifi", ("fault" if self.at == 3 else "muted") if bad else "ink"
        if look != getattr(self, "_look_was", None):
            self._look_was = look
            self.status.setText(text)
            self.status.icon, self.status.colour = look[1:]
            self.status.setToolTip("Connection settings")
            self.arrange()

    def _show_sheet(self):
        w, s, choosing = self.work, self.sheet, self.at < 2
        s.drop = either(EMPTY, TAP)[w.source]
        s.travel = w.settings.show_travel and self.at == 2
        s.show_settings(w.settings)
        shapes = w.shapes if choosing and w.source == "shapes" else []
        s.hold(shapes, w.chosen if self.at == 0 or len(shapes) > 1 else -1, choosing and w.source == "model" and bool(w.model))
        itself = self.at == 0 and w.source not in ("text", "map") or w.by_hand      # not its lines, but the picture, the model or the shapes
        if self.at == 3 and w.plotted:
            s.show_drawing(w.plotted, w.follow.t if w.running and getattr(w.job, "known", True) else None)
        elif w.drawing and not itself:
            s.show_drawing(w.drawing, self.player.t if self.at == 2 else None)
        elif w.source == "picture":
            s.show_picture(w.picture, w.style.fit or w.style.mode == "notes")
        else:
            s.show_picture(w.shaded if w.source == "model" else None, False)

    def _zoomed(self, zoom):
        self.percent.show_zoom(zoom)
        self.less.setEnabled(zoom > 1)
        self.more.setEnabled(zoom < 16)
        self.whole.setEnabled(zoom > 1)
        if self.narrow:                                     # there it is only shown when there is something to fit
            self.whole.setVisible(zoom > 1)

    # ----- time

    def _clock(self):
        """Run the clock only while something moves."""
        w = self.work
        every = 16 if self.at == 2 and self.player.playing else 33 if w.running else 0
        if not every:
            self.beat.stop()
        elif not self.beat.isActive() or self.beat.interval() != every:
            self._last = time.monotonic()
            self.beat.start(every)

    def _tick(self):
        now = time.monotonic()
        dt, self._last = min(now - self._last, 1.0), now    # not more: a phone stops the clock while another app is in front
        if self.at == 2:
            self.player.tick(dt)
        w = self.work
        if w.running and w.follow:
            if w.job.state in ("drawing", "pausing", "paused", "lost") and getattr(w.job, "known", True):
                w.follow.step(dt if w.job.state in ("drawing", "lost") else 0, w.job.line)
                self.sheet.show_time(w.follow.t)
            if self.at == 3:
                self.plot.follow()
                self.setWindowTitle(f"{self.plot.bar.value() // 10} % drawn - Drawing Robot")

    def _played(self):
        if self.at == 2 and self.work.drawing:
            self.sheet.show_time(self.player.t)

    def _look(self):
        """Once a second: is the plotter's port there?"""
        s, p, self._looks = self.work.settings, self.plot, self._looks + 1
        found, other = usb.system.present(s.port) if s.link == "usb" else True, ""
        if not found and self.at == 3 and not self.work.running and self._looks % 3 == 0 or (not found and self.sender() is not self.second):
            other = next((name for name, _, likely in usb.system.ports() if likely and name != s.port), "")
        elif not found:
            other = p.other
        if (found, other) != (p.found, p.other):
            p.found, p.other = found, other
            if self.at == 3:
                p.refresh()
            self._bar()

    # ----- plotting

    def _told(self):
        """The plotter's work is at another point."""
        w = self.work
        if w.job and w.job.state == "done":
            w.follow.t = w.plotted.program.seconds
        if w.running and self.at != 3:
            return self.go(3)
        if not w.running:
            self.setWindowTitle("Drawing Robot")
            if w.job and w.job.state in ("done", "failed"):
                QApplication.alert(self)                    # the taskbar button lights up if another window is in front
        self._changed()
        self._clock()

    def _share(self):
        return f"{self.plot.bar.value() // 10}\u00a0% is drawn."

    def ask_stop(self):
        q = Question(self, "Stop the drawing?", f"{self._share()} You can start again from the beginning, but you can’t continue from here.",
                     "Keep drawing", "Stop now")
        q.said_yes.connect(lambda: self.work.running and self.work.job.stop())
        self._open_over(q)

    def _new(self):
        w = self.work
        w.forget()
        if w.source == "text" and w.page < w.pages - 1:
            w.set_page(w.page + 1)
            self._changed()
        else:
            self.go(0)

    # ----- files

    def _ask_file(self, title, kinds):
        name = kinds.split(" (")[0]
        folder = self.folders[name]
        if not isinstance(folder, str):
            folder = QStandardPaths.writableLocation(folder)
        if theme.touch:                                     # a phone knows the kinds of pictures, and would hide the rest
            path, _ = QFileDialog.getOpenFileName(self, title, "", kinds if name == "Pictures" else "")
        else:
            path, _ = QFileDialog.getOpenFileName(self, title, folder, f"{kinds};;All files (*)")
        if path:
            self.folders[name] = str(Path(path).parent)
            self.open(path)

    def open(self, path):
        """Draw this file."""
        if self.work.running:
            return
        self.work.forget()
        trouble = ""
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            self.work.open(local(path))
        except (PictureError, DocumentError, ModelError, MapError) as e:
            trouble = str(e)
        except OSError as e:
            trouble = f"This file can’t be read: {e.strerror or e}."
        finally:
            QApplication.restoreOverrideCursor()
        self.go(0)
        self.image.say(trouble)

    def _open_key(self):
        if not self.over and not self.work.running:
            self.image.ask()

    def _save_key(self):
        if not self.over and self.work.usable and not self.work.busy:
            self.save()

    def save(self):
        """The G-code as a file."""
        w = self.work
        name = w.title + (f", page {w.page + 1}" if w.source == "text" and w.pages > 1 else "")
        folder = self.folders.get("G-code") or QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
        start = f"{name}.gcode" if theme.touch else str(Path(folder) / f"{name}.gcode")
        path, _ = QFileDialog.getSaveFileName(self, "Save the G-code", start, "G-code (*.gcode)")
        if not path:
            return
        try:
            store(path, w.drawing.program.text().encode("ascii", "replace"))
            self.folders["G-code"] = str(Path(path).parent)
            self.plot.saved()
        except OSError as e:
            self._open_over(Notice(self, "Couldn’t save the file", f"{name_of(path)}: {e.strerror or e}. Try another folder."))

    def _path(self, e):
        """The file someone drags over the window, or nothing."""
        urls = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()] if e.mimeData().hasUrls() else []
        return urls[0] if urls and not self.work.running and not self.over else ""

    def dragEnterEvent(self, e):
        if self._path(e):
            e.setDropAction(Qt.DropAction.CopyAction)
            e.accept()
            self.sheet.drag = True
            self.sheet.update()

    def dragLeaveEvent(self, _):
        self.sheet.drag = False
        self.sheet.update()

    def dropEvent(self, e):
        self.dragLeaveEvent(e)
        path = self._path(e)
        if path:
            e.setDropAction(Qt.DropAction.CopyAction)
            e.accept()
            QTimer.singleShot(0, lambda: self.open(path))   # the other program waits until this event is over

    # ----- what lies over the window

    def _open_over(self, over):
        self.over = over
        over.closed.connect(lambda: self._closed(over))
        over.open()

    def _closed(self, over):
        if self.over is over:
            self.over = None
        self.sheet.chosen = -1
        self.sheet.update()

    def settings(self, page=0):
        if not self.over:
            self._open_over(SettingsView(self, self.work, page))

    def _slot(self, i):
        if self.over or self.work.running:
            return
        def at():
            x0, m, y0, sy = self.sheet.scale(still=True)
            rack, corner = self.work.settings.place(), self.sheet.pos()
            return corner.x() + x0 + (rack.slot_x + 10) * m, corner.y() + y0 + rack.slot_y(i) * sy
        panel = SlotPanel(self, self.work, i, at)
        panel.edit.connect(lambda: QTimer.singleShot(0, lambda: self.settings(1)))
        self._open_over(panel)
        self.sheet.chosen = i
        self.sheet.update()

    # ----- keyboard

    def _around(self):
        """Everything Tab goes through, in the order it is read."""
        page = self.pages[self.at]
        out = []
        for part in filter(None, (self.steps, page.scroll, page.foot, page.strip)):
            out += focusable(part)
        out += [w for w in (self.less, self.more, self.whole, self.status, self.tune) if w.isVisibleTo(self) and w.isEnabled()]
        return out + [s for s in reversed(self.sheet.slots) if s.isEnabled()]

    def focusNextPrevChild(self, forward):
        now, around = self.focusWidget(), self._around()
        if now is None or now is self or (now.isEnabled() and now.isVisible()):
            Ring.keys = True                                # not when Qt only needs a new place for the focus
        i = around.index(now) if now in around else -1 if forward else 0
        to = around[(i + (1 if forward else -1)) % len(around)]
        to.setFocus(Qt.FocusReason.TabFocusReason if forward else Qt.FocusReason.BacktabFocusReason)
        self._reveal(to)
        return True

    @staticmethod
    def _reveal(part):
        """Scroll until it is seen; of a long text the line that is typed in."""
        w = part
        while w is not None and not isinstance(w, QScrollArea):
            w = w.parentWidget()
        if w is not None and isinstance(part, QPlainTextEdit):
            at = part.viewport().mapTo(w.widget(), part.cursorRect().center())
            w.ensureVisible(at.x(), at.y(), 0, 40)
        elif w is not None:
            w.ensureWidgetVisible(part, 0, 24)

    def _back(self):
        """A phone's own way back was used: one step, as long as there is one."""
        if self.at == 1 and self.style_.more:
            self.style_.back.click()
        elif self.at and not self.work.running:
            self.go(self.at - 1)
        else:
            return False
        return True

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Space and self.at == 2:
            self.player.toggle()
        elif e.key() != Qt.Key.Key_Back or not self._back():
            super().keyPressEvent(e)

    # ----- the end

    def closeEvent(self, e):
        w = self.work
        if w.running and (w.settings.link == "usb" or w.job.state in ("connecting", "copying")):
            e.ignore()
            if not self.over:
                q = Question(self, "Stop and close?", f"{self._share()} The plotter only draws while this {either('window', 'app')} is open.", "Keep drawing", "Stop and close")
                q.said_yes.connect(self._stop_and_close)
                self._open_over(q)
            return
        self._leave()

    def _stop_and_close(self):
        job = self.work.job
        if self.work.running:
            job.stop()
            job.wait(5)
        self.work.job = None
        self.close()

    def _leave(self):
        self.second.stop()
        self.beat.stop()
        self.work.settings.window = bytes(self.saveGeometry().toBase64()).decode()
        self.work.save()
