"""Starts the program."""
import datetime
import sys
import traceback
from pathlib import Path

from PySide6.QtCore import QStandardPaths, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication

from . import __version__


def folder():
    """Where the settings and the log are kept: AppData\\Local\\Drawing Robot"""
    return Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation))


def note(kind, error, trace):
    """Write down what went wrong, so it can be looked up later."""
    text = "".join(traceback.format_exception(kind, error, trace))
    if sys.stderr:
        sys.stderr.write(text)
    try:
        path = folder() / "log.txt"
        path.parent.mkdir(parents=True, exist_ok=True)
        old = path.read_text("utf8")[-100_000:] if path.exists() else ""
        path.write_text(f"{old}\n{datetime.datetime.now():%Y-%m-%d %H:%M:%S}  Drawing Robot {__version__}\n{text}", "utf8")
        return path
    except OSError:
        return None


def main(args=None):
    args = sys.argv if args is None else args
    if sys.platform == "android":
        from .link import phone
        phone.start()
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(args[:1])
    app.setApplicationName("Drawing Robot")
    from .ui import theme                   # after the program's name is set and Qt runs
    from .ui.overlay import Notice
    from .ui.window import Window, icon
    from .ui.work import Work
    app.setWindowIcon(icon())
    theme.start()
    work = Work(folder() / "settings.json")
    theme.use(work.settings.theme)
    window = Window(work)

    def trouble(kind, error, trace):
        path = note(kind, error, trace)
        if window.over is None:
            window._open_over(Notice(window, "Something went wrong", f"{kind.__name__}: {error}. You can go on working."
                                     + (f" The details are in {path}." if path else "")))
    sys.excepthook = trouble
    window.show()
    if len(args) > 1:                       # a file dropped on the program's icon
        window.open(args[1])
    return app.exec()
