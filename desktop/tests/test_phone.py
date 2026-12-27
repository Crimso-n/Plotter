"""The program on a phone: the cable, the Wi-Fi, files, and going on with the screen off."""
import importlib
import os
import sys
import threading
import time
from types import SimpleNamespace

import pytest
import tour
from fake_android import Phone
from PySide6.QtCore import QFile, QFileInfo, Qt
from PySide6.QtWidgets import QLabel, QTextEdit
from test_link import Seen, commands, program, until
from test_touch import P, finger
from test_window import drawn, flaws, photo

from drawing_robot.link import awake, usb, wifi
from drawing_robot.link.job import Problem
from drawing_robot.ui import files, overlay, settings_view, theme, window


@pytest.fixture
def android(monkeypatch):
    """The program runs on a pretend phone."""
    a = Phone()
    monkeypatch.setitem(sys.modules, "jnius", a.jnius)
    monkeypatch.setitem(os.environ, "QT_SCALE_FACTOR", "1")
    monkeypatch.setattr(threading.Thread, "run", threading.Thread.run)
    monkeypatch.delitem(sys.modules, "drawing_robot.link.phone", raising=False)
    link = importlib.import_module("drawing_robot.link.phone")
    link.start()
    for module in (awake, wifi):
        monkeypatch.setattr(module, "sys", SimpleNamespace(platform="android"))
    monkeypatch.setattr(usb, "system", link)
    monkeypatch.setattr(usb, "ANSWER", .6)
    monkeypatch.setattr(usb, "PATIENCE", .6)
    a.link = link
    yield a
    a.pull()


def words(w):
    return " ".join(l.text() for l in w.findChildren(QLabel) if l.isVisible())


def problem():
    with pytest.raises(Problem) as e:
        usb.test("COM5")
    return e.value.title, e.value.text


def test_the_bars_have_the_programs_colour(phone, android, monkeypatch):
    """It may be light on a phone that is dark. Java gets the colour as a whole number with a sign."""
    monkeypatch.setattr(theme, "sys", SimpleNamespace(platform="android"))
    for name, colour in (("dark", 0xff121314), ("light", 0xfff1f2ee)):
        theme.use(name)
        assert android.ground == colour - 2 ** 32


@pytest.mark.parametrize("across,scale,way", [(411, 1.1417, 1), (360, 1, 1), (800, None, 6)])
def test_how_it_is_held(android, monkeypatch, across, scale, way):
    """Every phone shows as much as one that is 360 wide. A tablet lies on its side and shows what a computer does."""
    monkeypatch.delitem(os.environ, "QT_SCALE_FACTOR")
    android.across = across
    android.link.start()
    assert android.held == way and os.environ.get("QT_SCALE_FACTOR") == (f"{scale:.4f}" if scale else None)


def test_the_cable(android):
    a = android
    assert not usb.system.present("COM5") and problem()[0] == "No plotter found"
    m = a.put_in()
    assert usb.system.present("COM5") and usb.system.ports() == []
    usb.test("COM5", 250000)
    assert a.told == [(0x20, 0, bytes([0x90, 0xd0, 3, 0, 0, 0, 8])), (0x22, 3, b""), (0x22, 0, b"")]       # the speed; here I am; good-bye
    assert a.claimed == 0 and not a.open
    m.lines.clear()
    p, seen = program(40), Seen()
    usb.UsbJob("COM5", p, seen).start()
    seen.until("drawing")
    assert a.awake                                          # with the screen off it goes on
    seen.until("done")
    until(lambda: not a.awake and not a.open)
    assert m.lines == ["M115"] + commands(p) and m.most == usb.WAITING


def test_the_phone_asks_first(android):
    a = android
    a.put_in()
    a.allowed = False
    usb.test("COM5")
    a.allowed, a.asks = False, "no"
    begin = time.monotonic()
    title, text = problem()
    assert title == "The phone keeps the cable to itself" and "tap OK" in text and time.monotonic() - begin < 3


def test_a_cable_that_comes_loose(android):
    a = android
    m, p, seen = a.put_in(fast=20), program(300), Seen()
    usb.UsbJob("COM5", p, seen).start()
    until(lambda: len(m.lines) > 40)
    a.pull()
    begin = time.monotonic()
    seen.until("failed")
    assert seen.problems[-1].title == "The plotter was disconnected" and time.monotonic() - begin < .4
    until(lambda: not a.awake)


def test_nothing_answers(android):
    android.put_in(answers=False)
    assert problem() == ("The plotter doesn’t answer", "Check that the plotter has power.")


def test_the_sign_that_it_draws(phone, android):
    """The phone asks whether the app may show it: before the drawing, as the question would lie over Stop, and only if the cable is used."""
    drawn(phone)
    for link, asked in (("wifi", 0), ("usb", 1)):
        phone.work.set(link=link)
        for i in (1, 2, 3):
            assert android.signs == 0
            phone.go(i)
        assert android.signs == asked


def test_the_app_is_wiped_away(android):
    """The pen goes up first."""
    a = android
    m, seen = a.put_in(fast=20), Seen()
    p = program(300)
    usb.UsbJob("COM5", p, seen).start()
    until(lambda: len(m.lines) > 40)
    a.closing.run()                                         # Java calls it, then waits until the job lets go
    until(lambda: not a.awake)
    end = ["M410", *p.lift, "M84"]
    assert m.lines[-len(end):] == end and "M280 P0 S90" in end and seen.names[-1] == "stopped"
    a.link.closing.run()                                    # nothing is drawn: nothing to do
    assert m.lines[-1] == "M84"


def test_threads_say_goodbye_to_java(android):
    """Android ends the program when one doesn't, even after an error."""
    monkey = threading.excepthook
    threading.excepthook = lambda _: None
    try:
        for name, work in (("good", lambda: None), ("bad", lambda: 1 / 0)):
            threading.Thread(target=work, name=name).start()
        until(lambda: sorted(android.left) == ["bad", "good"])
    finally:
        threading.excepthook = monkey


def test_the_plotters_own_wifi(android):
    """It has no internet, so the phone would ask the mobile network for the plotter."""
    a = android
    wifi.WifiJob("127.0.0.1:9", program(), Seen())._connect(.2)
    assert a.net == "home"
    a.networks = ["mobile"]
    a.link.use_wifi()
    assert a.net is None


def test_no_word_of_ports(phone, android, monkeypatch):
    w = phone
    drawn(w)
    w.go(3)
    w._look()
    tour.wait(most=.02)
    assert not flaws(w) and "Put its USB cable into this phone" in words(w) and w.plot.choose.text() == "Change the connection"
    assert not w.plot.begin.isEnabled() and w.status.text() == "Not connected"
    w.plot.choose.click()
    v = w.over
    assert not flaws(w) and "USB adapter" in words(w) and not hasattr(v, "port")
    for there, says in ((False, "No plotter found"), (True, "The plotter answers.")):
        m = android.put_in() if there else None
        v.test.click()
        assert not v.test.isEnabled() and tour.wait(v.test.isEnabled, 2) and says in words(v.answer) and not flaws(w)
    v.link.options[1].click()
    assert not flaws(w) and "192.168.0.1" in words(w)
    assert v.host.inputMethodHints() & Qt.InputMethodHint.ImhNoPredictiveText       # the phone doesn't correct an address
    v.link.options[0].click()
    v.close_it()
    w._look()
    tour.wait(most=.02)
    assert "On the USB cable" in words(w) and w.status.text() == "Connected" and not flaws(w)
    m.lines.clear()
    w.plot.begin.click()
    assert tour.wait(lambda: w.work.job and w.work.job.state == "done", 20)
    assert m.lines == ["M115"] + commands(w.work.plotted.program) and "COM" not in words(w) + w.status.text()


def test_files_with_an_address(phone, monkeypatch, tmp_path):
    """A phone gives content://… instead of a place on the disk."""
    far = lambda path: str(tmp_path / path.split("/")[-1]) if "://" in path else path
    monkeypatch.setattr(files, "QFile", type("Far", (QFile,), {"__init__": lambda self, path: QFile.__init__(self, far(path))}))
    monkeypatch.setattr(files, "QFileInfo", lambda path: QFileInfo(far(path)))
    asked, w = [], phone
    monkeypatch.setattr(window.QFileDialog, "getOpenFileName", lambda parent, title, folder, kinds: asked.append((folder, kinds)) or (here, ""))
    monkeypatch.setattr(window.QFileDialog, "getSaveFileName", lambda parent, title, name, kinds: (f"content://disk/{name}", ""))
    (tmp_path / "photo.png").write_bytes(open(photo("a.png"), "rb").read())
    here = "content://media/photo.png"
    w.image.ask()
    assert w.work.source == "picture" and w.work.picture.name == "photo.png" and "png" in asked[0][1]
    (tmp_path / "list.txt").write_text("Milk")
    here = "content://disk/list.txt"
    w.image.ask()
    assert w.work.text == "Milk" and asked[0][0] == ""
    w.work.show_source("model")
    w.image.ask()
    assert asked[-1][1] == ""                               # phones don't know what an .stl is, and would hide it
    here = "content://disk/gone.png"
    w.image.ask()
    assert "can’t be read" in words(w) and not flaws(w)
    drawn(w)
    before = tmp_path / f"{w.work.title}.gcode"
    before.write_text("G1 X1\n" * 900_000)
    w.save()
    assert before.read_text() == w.work.drawing.program.text()                      # nothing is left of the longer one before


def test_the_licences_open_in_the_app(phone, monkeypatch, tmp_path):
    w = phone
    (tmp_path / "licences.txt").write_text("\n".join(f"Line {i} of a long text" for i in range(400)), "utf8")
    monkeypatch.setattr(settings_view, "ASSETS", tmp_path)
    w.settings(6)
    link, = [k for k in w.over.pages[6].findChildren(settings_view.Link) if "licences" in k.text()]
    link.click()
    r = w.overs()[-1]
    assert isinstance(r, overlay.Reading) and not flaws(w)
    text = r.findChild(QTextEdit)
    finger(w, text.viewport(), P(100, 300), P(100, 100), reveal=False)
    assert text.verticalScrollBar().value() > 150
    r.back()
    assert w.over and w.over.panel.title == "This app"
