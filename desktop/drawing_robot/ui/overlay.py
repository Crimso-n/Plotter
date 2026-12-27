"""What lies over the window: the ring around the part that has the keyboard, questions, and small panels."""
from PySide6.QtCore import QEvent, QPoint, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QTransform
from PySide6.QtWidgets import QApplication, QLineEdit, QPlainTextEdit, QScrollArea, QTextEdit, QWidget
from shiboken6 import isValid

from . import theme
from .controls import Key, Row, Stack, Text, clear, flick, focusable, size_of, still
from .theme import box, font, painting


class Ring(QWidget):
    """The blue outline around what the keyboard is on. As in a browser it only shows once Tab is used, except around a field."""
    SPACE = 3
    keys = False                            # whether the last step was made with the keyboard

    def __init__(self, window):
        super().__init__(window)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.hide()
        self.on, self.field, self._watched, self._whole = None, None, [], QRect()
        QApplication.instance().focusChanged.connect(self._moved)

    def _moved(self, _, new):
        if QApplication.mouseButtons() != Qt.MouseButton.NoButton:
            Ring.keys = False
        for w in filter(isValid, self._watched):            # some may be gone, with the settings they were in
            w.removeEventFilter(self)
        self.on, self._watched = None, []
        if new not in (None, self.window()) and self.window().isAncestorOf(new) and (Ring.keys or isinstance(new, (QLineEdit, QPlainTextEdit)) or hasattr(new, "ring")):
            self.on, self.field = getattr(new, "ring", new), new
            w = self.on
            while w is not None and w is not self.window():
                self._watched.append(w)
                w.installEventFilter(self)
                w = w.parentWidget()
        self._place()

    def eventFilter(self, _, e):
        if e.type() in (QEvent.Type.Move, QEvent.Type.Resize, QEvent.Type.Show, QEvent.Type.Hide):
            self._place()
        return False

    def _place(self):
        w = self.on
        if w is None or not w.isVisible() or w.visibleRegion().isEmpty():
            return self.hide()
        self._tell()
        m, inside = self.SPACE + 3, lambda a: QRect(a.mapTo(self.window(), QPoint(0, 0)), a.size())
        self._whole = seen = inside(w).adjusted(-m, -m, m, m)
        for a in self._watched:                             # half scrolled out of sight: so is its outline
            if isinstance(a, QScrollArea) and not inside(a).contains(inside(w)):
                seen = seen & inside(a)
        self.setGeometry(seen)
        self.raise_()
        self.show()
        self.update()

    def _tell(self):
        """Android has to know where the field is, for a finger that wants to copy or paste. Qt doesn't tell it when what is around the field moves."""
        way, at = QApplication.inputMethod(), self.field.mapTo(self.window(), QPoint(0, 0))
        way.setInputItemTransform(QTransform.fromTranslate(at.x(), at.y()))
        way.setInputItemRectangle(QRectF(self.field.rect()))
        way.update(Qt.InputMethodQuery.ImInputItemClipRectangle)

    def paintEvent(self, _):
        with painting(self) as p:
            r = self._whole.translated(-self.pos())
            box(p, r.x(), r.y(), r.width(), r.height(), None, 7, theme.now.blue, 3)


class Over(QWidget):
    """Something over the window that keeps the keyboard until it is closed. Escape and a click beside it close it."""
    closed = Signal()

    def __init__(self, window, name, panel, scrim=True):
        super().__init__(window)
        self.setAccessibleName(name)
        self.panel, self.scrim = panel, scrim
        panel.setParent(self)
        self._before = window.focusWidget()
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)

    def open(self, first=None):
        self.resize(self.parentWidget().size())
        self.show()
        self.raise_()
        (first or next(iter(focusable(self.panel)), self)).setFocus(Qt.FocusReason.OtherFocusReason)

    def close_it(self):
        if not self.isHidden():
            self.hide()
            if self._before is not None:
                try:
                    self._before.setFocus(Qt.FocusReason.OtherFocusReason)
                except RuntimeError:        # it is gone
                    pass
            self.closed.emit()
            self.deleteLater()

    def focusNextPrevChild(self, forward):
        around, now = focusable(self.panel), self.window().focusWidget()
        if now is None or (now.isEnabled() and now.isVisible()):
            Ring.keys = True
        if around:
            i = around.index(now) if now in around else -1 if forward else 0
            around[(i + (1 if forward else -1)) % len(around)].setFocus(Qt.FocusReason.TabFocusReason if forward else Qt.FocusReason.BacktabFocusReason)
        return True

    def back(self):
        """A phone's own way back was used."""
        self.close_it()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.close_it()
        elif e.key() == Qt.Key.Key_Back:
            self.back()
        e.accept()                          # no key reaches what is behind

    def mousePressEvent(self, e):
        if not self.panel.geometry().contains(e.position().toPoint()):
            self.close_it()

    def wheelEvent(self, e):
        e.accept()

    def event(self, e):
        if e.type() == QEvent.Type.LayoutRequest:
            self.arrange()
        return super().event(e)

    def resizeEvent(self, _):
        self.arrange()

    def arrange(self):
        """In the middle."""
        room = self.parentWidget().rect()
        if isinstance(self.panel, Stack):
            self.panel.within(room.width() - 32)
        w, h = min(self.panel.sizeHint().width(), room.width() - 32), min(size_of(self.panel, 0), room.height() - 32)
        self.panel.setGeometry(room.x() + (room.width() - w) // 2, room.y() + (room.height() - h) // 2, w, h)

    def paintEvent(self, _):
        if self.scrim:
            with painting(self) as p:
                p.fillRect(self.rect(), theme.now.scrim)


class Panel(Stack):
    """A card with a thin border."""

    def paintEvent(self, _):
        with painting(self) as p:
            box(p, 0, 0, self.width(), self.height(), theme.now.surface, 8, theme.now.edge)


class Notice(Over):
    """Says something that has to be read before going on."""

    def __init__(self, window, title, text, keep="OK", do_it=None):
        panel = Panel(352, 24, 24, 24)
        super().__init__(window, title, panel)
        panel.add(Text(title, "head"))
        panel.add(Text(text, "body"), 8)
        self.keep, self.yes = Key(keep, "main"), do_it and Key(do_it, "fault", big=True)
        panel.add(Row(*filter(None, (self.keep, self.yes))), 24)
        self.keep.clicked.connect(self.close_it)


class Reading(Over):
    """A long text, over the whole screen of a phone."""

    def __init__(self, window, title, text):
        super().__init__(window, title, Panel())
        self.head, self.page, self.keep = Text(title, "head"), QTextEdit(), Key("Close", "main")
        self.page.setFrameShape(QTextEdit.Shape.NoFrame)
        self.page.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        self.page.setFont(font(13, 400))
        self.page.setPlainText(text)
        clear(self.page)
        flick(self.page)
        for w in (self.head, self.page, self.keep):
            w.setParent(self.panel)
        self.keep.clicked.connect(self.close_it)

    def hideEvent(self, _):
        still(self.page)

    def arrange(self):
        r = self.parentWidget().rect().adjusted(8, 8, -8, -8)
        self.panel.setGeometry(r)
        self.head.setGeometry(16, 16, r.width() - 32, 28)
        self.page.setGeometry(12, 52, r.width() - 24, r.height() - 120)
        self.keep.setGeometry(16, r.height() - 56, r.width() - 32, self.keep.sizeHint().height())


class Question(Notice):
    """Asks before something that cannot be undone. Keeping things as they are is the main button."""
    said_yes = Signal()

    def __init__(self, window, title, text, keep, do_it):
        super().__init__(window, title, text, keep, do_it)
        self.yes.clicked.connect(self._yes)

    def _yes(self):
        self.said_yes.emit()
        self.close_it()
