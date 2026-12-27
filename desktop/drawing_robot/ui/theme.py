"""The look: the owner's Scriber colours, the Saira letters and the icons."""
import sys
from contextlib import contextmanager
from functools import lru_cache
from types import SimpleNamespace

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QGuiApplication, QPainter, QPalette, QPen
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QToolTip, QWidget

from ..core.picture import ASSETS

THEMES = {name: SimpleNamespace(name=name, **{k: QColor(v) for k, v in colours.items()}) for name, colours in {
    "light": dict(ground="#f1f2ee", surface="#fbfbf8", recess="#e2e4de", ink="#141516", on_ink="#fbfbf8", muted="#565b5c", rule="#c9ccc5",
                  edge="#747976", blue="#1f35ff", on_blue="#ffffff", fault="#b3261e", scrim="#80141516", pen="#141516", pen_edge="#141516"),
    "dark": dict(ground="#121314", surface="#1c1e1f", recess="#08090a", ink="#f1f2ee", on_ink="#121314", muted="#a6aba8", rule="#3a3e3f",
                 edge="#7f8583", blue="#5c8fff", on_blue="#0b0c12", fault="#ff8f7d", scrim="#a6000000", pen="#000000", pen_edge="#7f8583"),
}.items()}
now = THEMES["light"]                       # the colours in use; always read as theme.now
moves = True                                # whether parts glide; follows Windows' "Animation effects"
touch = sys.platform == "android"           # a finger instead of a mouse

ICONS = {
    "picture": '<path d="M4 5h16v14H4zM4 16l5-5 4 4 2.5-2.5L20 17"/><circle cx="15.5" cy="9" r="1.4"/>',
    "text": '<path d="M6 6h12M12 6v13"/>',
    "cube": '<path d="M12 3.5l7.5 4.2v8.6L12 20.5l-7.5-4.2V7.7zM4.5 7.7L12 12l7.5-4.3M12 12v8.5"/>',
    "route": '<path d="M8 18.5h6a3.2 3.2 0 0 0 0-6.4h-4a3.2 3.2 0 0 1 0-6.6h6"/><circle cx="6" cy="18.5" r="2"/><circle cx="18" cy="5.5" r="2"/>',
    "shapes": '<path d="M4 4h9v9H4z"/><circle cx="15.5" cy="15.5" r="4.7"/>',
    "open": '<path d="M4 19V5.5h5.5l2 2.5H20v11z"/>',
    "line": '<path d="M5.5 18.5l13-13"/>', "circle": '<circle cx="12" cy="12" r="7.5"/>', "square": '<path d="M5 5h14v14H5z"/>',
    "polygon": '<path d="M12 3.8l7.1 4.1v8.2L12 20.2l-7.1-4.1V7.9z"/>',
    "usb": '<path d="M9 3v5M15 3v5M6 8h12v3.5a6 6 0 0 1-12 0zM12 17.5V21"/>',
    "wifi": '<path d="M3.5 9.5a12 12 0 0 1 17 0M6.5 13a7.8 7.8 0 0 1 11 0M9.5 16.3a3.6 3.6 0 0 1 5 0M12 19.4v.2"/>',
    "tune": '<path d="M4 7.5h8M17 7.5h3M4 16.5h3M12 16.5h8"/><circle cx="14.5" cy="7.5" r="2.4"/><circle cx="9.5" cy="16.5" r="2.4"/>',
    "plus": '<path d="M12 6v12M6 12h12"/>', "minus": '<path d="M6 12h12"/>', "tick": '<path d="M5.5 12.5l4.3 4.3L18.5 8"/>',
    "warn": '<path d="M12 4l9 16H3zM12 10v4.5M12 17v.4"/>', "down": '<path d="M7 10l5 5 5-5"/>', "back": '<path d="M14 7l-5 5 5 5"/>', "next": '<path d="M10 7l5 5-5 5"/>',
    "close": '<path d="M6 6l12 12M18 6L6 18"/>', "landscape": '<path d="M4 7h16v10H4z"/>', "portrait": '<path d="M7 4h10v16H7z"/>',
    "sheet": '<path d="M6 3.5h12v17H6zM9 8h6M9 12h6"/>', "pen": '<path d="M12 21l-3-6V4h6v11zM9 8h6"/>',
    "fit": '<path d="M4 9V4.5h5M15 4.5h5V9M20 15v4.5h-5M9 19.5H4V15"/>', "bin": '<path d="M5 7h14M10 7V4.5h4V7M7 7l1 12.5h8L17 7"/>',
    "turn_cw": '<path d="M5 12a7 7 0 1 0 2.4-5.3M7.8 3v4H4"/>', "turn_ccw": '<path d="M19 12a7 7 0 1 1-2.4-5.3M16.2 3v4H20"/>',
    "play": '<path d="M8 6v12l10-6z" fill="currentColor" stroke="none"/>',
    "pause": '<path d="M7 5h3.5v14H7zM13.5 5H17v14h-3.5z" fill="currentColor" stroke="none"/>',
}

# For Qt's own scroll bars and lists. Not for the whole program: a style sheet there resets the colours of parts when they are first shown.
BAR = """
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {edge}; border-radius: 2px; margin: 0 2px; min-height: 32px; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ background: none; border: none; height: 0; }}
"""
LIST = BAR + """
QComboBox {{ combobox-popup: 0; }}
QAbstractItemView {{ background: {surface}; color: {ink}; border: 1px solid {edge}; outline: 0; padding: 4px 0; }}
QAbstractItemView::item {{ min-height: {row}px; padding: 0 11px; }}
QAbstractItemView::item:selected {{ background: {recess}; color: {ink}; }}
"""


def start():
    """Letters and base style; once, before the first window."""
    global moves
    app = QApplication.instance()
    app.setStyle("Fusion")
    for f in sorted((ASSETS / "fonts").glob("*.ttf")):
        QFontDatabase.addApplicationFont(str(f))
    app.setFont(font(15))
    if sys.platform == "win32":
        import ctypes
        on = ctypes.c_int(1)
        ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(on), 0)      # SPI_GETCLIENTAREAANIMATION
        moves = bool(on.value)


def use(name):
    """Switch to light or dark, everywhere at once."""
    global now
    now, app = THEMES[name], QApplication.instance()
    QGuiApplication.styleHints().setColorScheme(Qt.ColorScheme.Dark if name == "dark" else Qt.ColorScheme.Light)    # Windows' title bar
    if sys.platform == "android":
        from ..link.phone import bars
        bars(now.ground)
    pal, R = QPalette(), QPalette.ColorRole
    for role, colour in ((R.Window, now.ground), (R.WindowText, now.ink), (R.Base, now.surface), (R.AlternateBase, now.recess), (R.Text, now.ink),
                         (R.Button, now.surface), (R.ButtonText, now.ink), (R.Highlight, now.blue), (R.HighlightedText, now.on_blue),
                         (R.PlaceholderText, now.muted), (R.ToolTipBase, now.surface), (R.ToolTipText, now.ink)):
        pal.setColor(role, colour)
    app.setPalette(pal)
    QToolTip.setPalette(pal)
    QToolTip.setFont(font(13, 400))
    for w in app.allWidgets():
        if hasattr(w, "restyle"):
            w.restyle()
        QWidget.update(w)                   # not w.update(): lists have another function of that name


def either(mouse, finger):
    """What to say or how large to make something, on a computer and on a phone."""
    return finger if touch else mouse


def sheet(text):
    return text.format(row=either(32, 44), **{k: v.name() for k, v in vars(now).items() if isinstance(v, QColor)})


@lru_cache(maxsize=None)
def font(size, weight=500, even=False):
    """even: all digits equally wide, for numbers that change or stand under each other."""
    f = QFont({400: "Saira", 500: "Saira Medium", 600: "Saira SemiBold"}[weight])
    f.setPixelSize(size)
    f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    if even:
        f.setFeature(QFont.Tag("tnum"), 1)
    return f


@lru_cache(maxsize=None)
def _svg(name, colour, weight):
    return QSvgRenderer(QByteArray(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{colour}" stroke-width="{weight}" '
        f'stroke-linecap="square">{ICONS[name].replace("currentColor", colour)}</svg>'.encode()))


def icon(p, name, x, y, colour, size=20, weight=1.8):
    _svg(name, colour.name(), weight).render(p, QRectF(x, y, size, size))


@contextmanager
def painting(widget):
    p = QPainter(widget)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
    try:
        yield p
    finally:
        p.end()


def box(p, x, y, w, h, fill, radius=4, line=None, width=1):
    """A filled rectangle with round corners; line: colour of a border inside it."""
    d = width / 2 if line else 0
    p.setPen(QPen(line, width) if line else Qt.PenStyle.NoPen)
    p.setBrush(fill if fill else Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(QRectF(x + d, y + d, w - 2 * d, h - 2 * d), max(0, radius - d), max(0, radius - d))


def write(p, text, x, y, w, h, colour, size=15, weight=500, align="left", even=False):
    """One line of text in a box, cut with "…" if it is too long."""
    f = font(size, weight, even)
    p.setFont(f)
    p.setPen(colour)
    side = {"left": Qt.AlignmentFlag.AlignLeft, "right": Qt.AlignmentFlag.AlignRight, "centre": Qt.AlignmentFlag.AlignHCenter}[align]
    if p.fontMetrics().horizontalAdvance(text) > w + 1:
        text = p.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, int(w))
    p.drawText(QRectF(x, y, w, h), side | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextDontClip | Qt.TextFlag.TextSingleLine, text)


def dot(p, x, y, size, colour):
    """A pen's colour. A dark one gets a rim on dark ground."""
    colour = QColor(colour)
    rim = now.name == "dark" and colour.lightness() < 90
    p.setPen(QPen(now.edge, 1) if rim else Qt.PenStyle.NoPen)
    p.setBrush(colour)
    d = .5 if rim else 0
    p.drawEllipse(QRectF(x + d, y + d, size - 2 * d, size - 2 * d))
