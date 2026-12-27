"""Takes the real window through every state it can be in, with a pretend plotter on the other end.

As a program it makes pictures of them: python tests/tour.py FOLDER 1280x768 light [names...]
"""
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent.parent)]

from PySide6.QtCore import QEventLoop, Qt
from PySide6.QtWidgets import QApplication

from fake_marlin import FakeMarlin

TEXT = "# Shopping list\n1. Milk and čaj\n2. Bread\n- brown, not white\nCall Živa on Friday about the plotter parts and the new rods."


def start(theme_name="light", size=(1280, 768), moves=False):
    """The window as it is after the program starts, without a settings file. Narrower than 600: as on a phone."""
    app = QApplication.instance() or QApplication([])
    from drawing_robot.ui import theme
    from drawing_robot.ui.window import Window
    from drawing_robot.ui.work import Work
    if theme.now is None or not app.property("ready"):
        theme.start()
        app.setProperty("ready", True)
    theme.moves = moves
    as_phone(size[0] < 600)
    work = Work()
    work.settings.theme = theme_name
    theme.use(theme_name)
    w = Window(work)
    w.setWindowState(Qt.WindowState.WindowNoState)
    w.resize(*size)
    w.show()
    wait(most=.02)
    return w


def as_phone(on):
    """Fingers instead of a mouse, and no ports to choose from."""
    from drawing_robot.link import usb
    from drawing_robot.ui import theme
    theme.touch, usb.system.NAMED = on, not on


def wait(until=lambda: False, most=20):
    """Let the program run until something is so. True if it became so in time."""
    app, end = QApplication.instance(), time.monotonic() + most
    while time.monotonic() < end and not until():
        app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 10)
        time.sleep(.002)
    app.processEvents()
    return bool(until())


class Plug:
    """The plotter's cable: a link called COM5 in the current folder."""

    def __init__(self, window):
        self.window, self.marlin = window, None

    def put_in(self, **how):
        self.pull()
        self.marlin = FakeMarlin(**how)
        os.symlink(self.marlin.name, "COM5")
        self.window._look()
        return self.marlin

    def pull(self):
        if self.marlin:
            self.marlin.close()
            self.marlin = None
        if os.path.lexists("COM5"):
            os.unlink("COM5")
        self.window._look()


def finished(work):
    return lambda: work.usable and not work.busy


def tour(w, shot, sample=3, detail=None):
    """Goes everywhere and calls shot(name) at each stop. The current folder must be one of its own."""
    work, plug = w.work, Plug(w)
    plug.put_in()
    wait(most=.02)
    shot("Start")
    if detail:
        work.detail[1] = detail
    w.image.choices["picture"].thumbs.options[sample].click()
    assert wait(finished(work))
    shot("Main")
    w.image.way.options[1].click()
    w.image.size.options[1].click()
    assert wait(finished(work))
    shot("Portrait")
    w.image.way.options[0].click()
    w.image.size.options[0].click()
    assert wait(finished(work))
    w.image.next.click()
    shot("Style")
    w.style_.options.click()
    shot("StyleMore")
    w.style_.back.click()
    w.style_.next.click()
    w.player.play(False)
    w.player.go(work.drawing.program.seconds * .27)
    shot("Preview")
    w.preview.code.click()
    shot("PreviewCode")
    w.preview.code.click()
    w.preview.next.click()
    shot("Plot")
    plug.pull()
    shot("Missing")
    plug.put_in(fast=1500)
    w.plot.begin.click()
    assert wait(lambda: work.follow and work.follow.t > work.drawing.program.seconds * .4, 60)
    shot("Plotting")
    w.plot.pause.click()
    assert wait(lambda: work.job.state == "paused")
    shot("Paused")
    w.plot.resume.click()
    assert wait(lambda: work.job.state == "drawing")
    w.plot.stop.click()
    wait(most=.02)
    shot("Stop")
    w.over.keep.click()
    assert wait(lambda: work.job.state == "done", 60)
    wait(most=.1)
    shot("Done")
    w.plot.fresh.click()
    plug.pull()
    w._slot(1)
    wait(most=.02)
    shot("Pens")
    w.over.close_it()
    w.settings(0)
    wait(most=.02)
    shot("Settings")
    for i, name in enumerate(("PenList", "SetLift", "SetRack", "SetSpeed", "SetMotors", "SetApp"), 1):
        w.over.show_page(i)
        wait(most=.02)
        shot(name)
    w.over.close_it()
    w.image.tabs.options[1].click()
    wait(most=.02)
    shot("TextEmpty")
    w.image.choices["text"].typing.setPlainText(TEXT)
    assert wait(lambda: work.text and finished(work)())
    shot("Text")
    w.image.next.click()
    shot("Handwriting")


def others(w, shot):
    """The same for 3D models, maps and shapes."""
    work, choose, how = w.work, w.image.choices, w.style_.choices

    def tab(i):
        w.go(0)
        w.image.tabs.options[i].click()
        wait(most=.02)

    def ready():
        assert wait(finished(work)) and wait(lambda: work.source != "model" or work.shaded and not work.shader.busy)
    tab(2)
    shot("ModelEmpty")
    choose["model"].thumbs.options[1].click()
    ready()
    shot("Model")
    w.image.next.click()
    how["model"].through.click()
    ready()
    shot("ModelStyle")
    w.style_.options.click()
    shot("ModelMore")
    w.style_.back.click()
    how["model"].looks.options[1].click()
    ready()
    shot("Relief")
    tab(3)
    shot("MapEmpty")
    choose["map"].thumbs.options[0].click()
    ready()
    shot("Map")
    w.image.next.click()
    how["map"].views.options[1].click()
    ready()
    shot("MapStyle")
    w.style_.options.click()
    shot("MapMore")
    tab(4)
    ready()
    shot("Shapes")
    choose["shapes"].tiles[3].click()
    work.set_shape(x=110, y=90, size=60, copies=9, dx=8, dy=4, dturn=6, colour=(100, 0, 30, 0), dcolour=(-8, 8, 0, 0))
    ready()
    shot("ShapesTwo")
    w.image.next.click()
    shot("ShapesStyle")
    w.style_.options.click()
    shot("ShapesMore")


if __name__ == "__main__":
    folder, size, look, only = Path(sys.argv[1]).resolve(), sys.argv[2], sys.argv[3], sys.argv[4:]
    folder.mkdir(parents=True, exist_ok=True)
    os.chdir(tempfile.mkdtemp())
    window = start(look, tuple(map(int, size.split("x"))))

    def picture(name):
        if not only or name in only:
            QApplication.processEvents()
            window.grab().save(str(folder / f"{name}-{size}-{look}.png"))
    tour(window, picture)
    others(window, picture)
    print("done", size, look)
