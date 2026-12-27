import json
import subprocess
import threading
import time
from pathlib import Path

import numpy as np
import pytest
import serial
from fake_marlin import FakeMarlin

from drawing_robot.core.lines import EMPTY, Lines
from drawing_robot.core.program import make_program
from drawing_robot.core.settings import Settings
from drawing_robot.link import usb, wifi
from drawing_robot.link.follow import Follow
from drawing_robot.link.job import Problem

TESTS = Path(__file__).parents[2] / "tests"


def program(strokes=6, pens=(3,), **setup):
    j = [Lines.of([np.array([[20.0, 20 + 3 * i], [60, 20 + 3 * i], [90, 21 + 3 * i]]) for i in range(strokes)]) if q in pens else EMPTY for q in range(4)]
    return make_program(j, Settings(**setup))


def commands(p):
    return [c for l in p.lines if (c := l.split(";")[0].strip())]


class Seen:
    """The states a job went through."""

    def __init__(self):
        self.names, self.problems = [], []

    def __call__(self, name, problem):
        self.names.append(name)
        self.problems.append(problem)

    def until(self, name, seconds=5):
        end = time.time() + seconds
        while time.time() < end:
            if name in self.names:
                return True
            time.sleep(.002)
        raise AssertionError(f"never {name}: {self.names} {self.problems}")


def until(f, seconds=5):
    end = time.time() + seconds
    while time.time() < end:
        if f():
            return True
        time.sleep(.002)
    raise AssertionError("waited in vain")


@pytest.fixture
def plotter():
    made = []

    def make(**k):
        made.append(FakeMarlin(**k))
        return made[-1]
    yield make
    for m in made:
        m.close()


@pytest.fixture(autouse=True)
def impatient(monkeypatch):
    monkeypatch.setattr(usb, "ANSWER", .6)
    monkeypatch.setattr(usb, "PATIENCE", .6)
    monkeypatch.setattr(wifi, "EVERY", .05)


def start(m, p):
    seen = Seen()
    return usb.UsbJob(m.name, p, seen).start(), seen


def test_usb_sends_the_whole_drawing(plotter):
    m, p = plotter(), program(40)
    job, seen = start(m, p)
    seen.until("done")
    assert m.lines == ["M115"] + commands(p) and m.most == usb.WAITING
    assert seen.names == ["connecting", "drawing", "done"] and job.line == max(i for i, l in enumerate(p.lines) if l.split(";")[0].strip())


@pytest.mark.parametrize("when,down", [("M280 P0 S30", True), ("M280 P0 S90", False)])
def test_usb_pause_and_resume(plotter, when, down):
    """Pausing lifts the pen; going on puts it back only if it was on the paper."""
    m, p = plotter(), program(30)
    m.on_line = lambda m, l: l == when and len(m.lines) > 60 and m.hold.clear()
    job, seen = start(m, p)
    until(lambda: len(m.queue) == 4 and not m.hold.is_set())
    m.on_line = None
    job.pause()
    seen.until("pausing")
    m.hold.set()
    seen.until("paused")
    n = len(m.lines)
    assert m.lines[-4:] == ["M400", "M280 P0 S90", "G4 P150", "M280 P0 S-1"]
    time.sleep(.2)
    assert len(m.lines) == n
    job.pause()                                                    # a second time: nothing
    job.resume()
    seen.until("done")
    last = [l for l in m.lines[:n - 4] if l in ("M280 P0 S30", "M280 P0 S90")][-1]
    lower = ["M280 P0 S30", "G4 P150", "M280 P0 S-1"] if last == "M280 P0 S30" else []
    assert m.lines[n:n + len(lower)] == lower and m.lines[1:n - 4] + m.lines[n + len(lower):] == commands(p)
    assert (last == when) == (down or not lower) and seen.names == ["connecting", "drawing", "pausing", "paused", "drawing", "done"]


def test_usb_stop(plotter):
    m, p = plotter(fast=20), program(30)
    job, seen = start(m, p)
    until(lambda: job.line > 30)
    job.stop()
    seen.until("stopped")
    n = len(m.lines)
    assert m.lines[-5:] == ["M410", "M280 P0 S90", "G4 P150", "M280 P0 S-1", "M84"] and m.quick == 1 and seen.problems[-1] is None
    job.stop(), job.resume(), job.pause()
    job.wait(2)
    time.sleep(.1)
    assert len(m.lines) == n and seen.names[-2:] == ["stopping", "stopped"]


def test_usb_stop_while_paused_and_while_homing(plotter):
    m = plotter()
    job, seen = start(m, program(30))
    until(lambda: job.line > 30)
    job.pause()
    seen.until("paused")
    job.stop()
    seen.until("stopped")
    assert m.lines[-1] == "M84"
    m = plotter()
    m.on_line = lambda m, l: l.startswith("G28") and time.sleep(.4)
    job, seen = start(m, program())
    until(lambda: m.queue and m.queue[0].startswith("G28"))
    job.stop()
    seen.until("stopped")                                          # the board halts itself then, and must be told so
    assert "off and on" in seen.problems[-1].text


def test_usb_what_goes_wrong(plotter, monkeypatch):
    def fails(m, p=None, port=None):
        seen = Seen()
        job = usb.UsbJob(port or m.name, p or program(30), seen).start()
        seen.until("failed")
        job.wait(2)
        assert not job.alive
        return seen.problems[-1], "drawing" in seen.names

    e, drew = fails(None, port="/dev/pts/99999")
    assert (e.title, drew) == ("No plotter on /dev/pts/99999", False) and "cable" in e.text
    e, drew = fails(plotter(answers=False))
    assert e.title.startswith("Nothing answers on") and not drew

    def pull(m, l):
        if len(m.lines) > 40:
            m.close()
    e, drew = fails(plotter(on_line=pull))
    assert (e.title, drew) == ("The plotter was disconnected", True)

    def restart(m, l):
        if len(m.lines) > 40:
            m.say("start\necho:Marlin 2.1.2.5")
    e, drew = fails(plotter(on_line=restart))
    assert (e.title, drew) == ("The plotter restarted", True)

    def silent(m, l):
        if len(m.lines) > 40:
            m.answers = False
    e, drew = fails(plotter(on_line=silent))
    assert (e.title, drew) == ("The plotter stopped answering", True)
    e, _ = fails(plotter(on_line=lambda m, l: l.startswith("G28") and m.kill("Homing Failed")))
    assert e.title == "The plotter didn’t find its corner" and "switch" in e.text
    e, _ = fails(plotter(on_line=lambda m, l: l.startswith("G0") and m.kill("Something else")))
    assert e.title == "The plotter stopped itself" and "Something else" in e.text

    def busy(*a, **k):
        raise serial.SerialException("could not open port 'COM5': PermissionError(13, 'Access is denied.', None, 5)")
    monkeypatch.setattr(serial, "Serial", busy)
    e, _ = fails(None, port="COM5")
    assert e.title == "COM5 is in use" and "Pronterface" in e.text


def test_usb_a_busy_plotter_is_not_silent(plotter):
    """Marlin says "busy" every 2 seconds during a long move."""
    def slow(m, l):
        if l == "G28 Y":
            for _ in range(5):
                time.sleep(.2)
                m.say("echo:busy: processing")
    m = plotter(on_line=slow)
    m.say("\x00\xff rubbish from before\nok\nok")
    seen = Seen()
    p = program()
    usb.UsbJob(m.name, p, seen).start()
    seen.until("done")
    assert m.lines[1:] == commands(p) and m.most <= usb.WAITING


def test_usb_stop_before_it_answers(plotter):
    m = plotter(answers=False)
    job, seen = start(m, program())
    until(lambda: m.lines)
    job.stop()
    seen.until("stopped", .5)


def test_ports():
    assert all(len(p) == 3 for p in usb.system.ports())
    assert usb.system.present("/dev/null") and not usb.system.present("/dev/no-such-port")


# ---- Wi-Fi, against the pretend board of the web page's tests

RUN = """const {startMock}=require(process.argv[1]+'/mock-esp3d.js');startMock(JSON.parse(process.argv[2])).then(m=>{console.log(m.port);
require('readline').createInterface({input:process.stdin}).on('line',l=>{const o=JSON.parse(l);if(o.set)Object.assign(m.o,o.set);
console.log(JSON.stringify({o:m.o,reqs:m.reqs}))})})"""


class Esp:
    def __init__(self, **o):
        self.p = subprocess.Popen(["node", "-e", RUN, str(TESTS), json.dumps(o)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.host = "127.0.0.1:" + self.p.stdout.readline().strip()
        self.lock = threading.Lock()

    def ask(self, **o):
        with self.lock:
            self.p.stdin.write(json.dumps({"set": o}) + "\n")
            self.p.stdin.flush()
            return json.loads(self.p.stdout.readline())

    def commands(self):
        import urllib.parse as u
        c = [u.unquote(r["url"].split("cmd=")[1]) for r in self.ask()["reqs"] if r["url"].startswith("/command")]
        return [x for x in c if x != "[ESP701]json"]

    def close(self):
        self.p.kill()
        self.p.wait()


@pytest.fixture
def esp():
    made = []

    def make(**o):
        made.append(Esp(**o))
        return made[-1]
    yield make
    for m in made:
        m.close()


def wire(m, p, **k):
    seen = Seen()
    return wifi.WifiJob(m if isinstance(m, str) else m.host, p, seen, **k).start(), seen


def test_wifi_draws(esp):
    m, p = esp(), program(20)
    job, seen = wire(m, p)
    seen.until("drawing")
    got = m.ask()
    r = got["reqs"]
    assert [q["url"].split("cmd=")[0] for q in r[:4]] == ["/command?", "/files?path=%2F", "/files?path=%2F", "/command?"]
    assert p.text() in r[2]["body"] and got["o"]["lastSize"] == len(p.text()) and job.progress == 1
    half = len(p.text()) // 2
    m.ask(processed=half)
    until(lambda: job.line > 5)
    assert job.line == p.line_of_byte(half) - 1
    m.ask(processed=len(p.text()))
    until(lambda: job.line == len(p.lines) - 1)
    m.ask(stream="no stream")
    seen.until("done")
    assert seen.names == ["connecting", "copying", "drawing", "done"]


def test_wifi_pause_resume_stop(esp):
    m, p = esp(), program(20)
    job, seen = wire(m, p)
    seen.until("drawing")
    for where, lower in (("M280 P0 S30", ["M280 P0 S30", "G4 P150", "M280 P0 S-1"]), ("M280 P0 S90", [])):
        n = [i for i, l in enumerate(p.lines) if l == where][5 if lower else 9]
        size = sum(len(l) + 1 for l in p.lines[:n + 1])
        m.ask(processed=size)                                      # it may have come this far just now
        k = len(m.commands())
        job.pause()
        until(lambda: job.state == "paused")
        assert m.commands()[k:] == ["[ESP701]action=PAUSE", "M400", "M280 P0 S90", "G4 P150", "M280 P0 S-1"]
        time.sleep(.2)
        assert job.state == "paused"
        k = len(m.commands())
        job.resume()
        until(lambda: job.state == "drawing" and len(m.commands()) >= k + len(lower) + 1)
        assert m.commands()[k:] == lower + ["[ESP701]action=RESUME"]
    k = len(m.commands())
    job.stop()
    seen.until("stopped")
    assert m.commands()[k:] == ["[ESP701]action=ABORT", "M410", "M280 P0 S90", "G4 P150", "M280 P0 S-1", "M84"]


@pytest.mark.parametrize("o,words", [
    (dict(stream="processing"), "The plotter is still drawing. Send again when it has finished."),
    (dict(stream="pause"), "The plotter is still drawing. Send again when it has finished."),
    (dict(total="100.00 KB", used="99.00 KB"), "Not enough space on the plotter. The job is 0.0 MB and 0.0 MB is free."),
    (dict(upload="failed"), "The plotter couldn't save the job. It says: Upload failed."),
    (dict(upload="reject"), "The plotter refused the upload. It says: Upload rejected."),
    (dict(start="Streaming already in progress"), "The plotter couldn't start the job. It says: Streaming already in progress."),
])
def test_wifi_refusals(esp, o, words):
    _, seen = wire(esp(**o), program())
    seen.until("failed")
    e = seen.problems[-1]
    assert f"{e.title}. {e.text}".replace("’", "'") == words


def test_wifi_big_job_same_name_and_no_board(esp):
    p = program()
    p.lines.append("; " + "x" * 3_600_000)
    m = esp()
    _, seen = wire(m, p)
    seen.until("failed")
    assert seen.problems[-1].title.replace("’", "'") == "This job is too big for the plotter's storage" and not m.ask()["reqs"]
    m = esp(total="100.00 KB", used="99.00 KB", files=[{"name": "drawing.gcode", "size": "90.00 KB"}])
    _, seen = wire(m, program())
    seen.until("drawing")                                          # the last drawing is replaced, so its room counts as free
    _, seen = wire("127.0.0.1:9", program())
    seen.until("failed")
    assert seen.problems[-1].title.replace("’", "'") == "Can't reach the plotter at 127.0.0.1:9"


def test_wifi_error_code_and_lost_contact(esp):
    m, p = esp(), program()
    _, seen = wire(m, p)
    seen.until("drawing")
    m.ask(code=7)
    seen.until("failed")
    assert "error 7" in seen.problems[-1].text
    m = esp()
    job, seen = wire(m, p)
    seen.until("drawing")
    m.close()
    seen.until("lost")
    job.stop()
    seen.until("failed", 12)
    assert "stop" in seen.problems[-1].title


def test_wifi_joins_a_running_job(esp):
    p = program(20)
    size = len(p.text())
    m = esp(stream="processing", total701=size, processed=size // 2)
    job, seen = wire(m, p, attach=True)
    seen.until("drawing")
    until(lambda: job.line > 0)
    assert job.line == p.line_of_byte(size // 2) - 1 and job.known and not any("ESP700" in c for c in m.commands())
    m = esp(stream="processing", total701=size + 9, processed=size // 2)
    job, seen = wire(m, p, attach=True)                            # another drawing: only how far it is
    seen.until("drawing")
    until(lambda: job.part > 0)
    assert not job.known and job.part == pytest.approx(.5, abs=.01)
    _, seen = wire(esp(), p, attach=True)
    seen.until("idle")
    _, seen = wire("127.0.0.1:9", p, attach=True)
    seen.until("idle")


def test_host_names():
    for typed, host in ((" http://esp3d.local/ ", "esp3d.local"), ("192.168.0.1", "192.168.0.1"), ("https://Plotter:8080/files?x=1", "Plotter:8080"), ("", "esp3d.local")):
        assert wifi.clean(typed) == host


# ---- following the pen

@pytest.mark.parametrize("slower", [.9, 1, 1.1])
def test_the_pen_is_followed(slower):
    """The plotter takes lines up to 16 moves ahead, and may be a bit slower or faster than worked out."""
    p = program(40, pens=(0, 3))
    f, t, worst, before, move = Follow(p), 0.0, 0, 0, np.cumsum([l[0] == "G" and l[1] in "0123" and l[2] == " " for l in p.lines])
    stops = [i for i, l in enumerate(p.lines) if l.startswith("M400")]
    while t < p.seconds * slower:
        t += .02
        now = t / slower                                           # where it really is, on the program's clock
        done = int(np.searchsorted(p.at, now, side="right")) - 1   # lines finished
        nxt = next((i for i in stops if i > done), len(p.lines) - 1)
        line = min(int(np.searchsorted(move, move[max(done, 0)] + 16)), nxt - 1, len(p.lines) - 1)
        got = f.step(.02, line)
        assert before <= got <= p.at[max(line, 0)] + 1e-9
        worst, before = max(worst, abs(got - now)), got
    assert worst < (2 if slower != 1 else .5), worst
    assert f.step(.02, len(p.lines) - 1) <= p.seconds


def test_following_a_long_line_without_stops():
    """The plotter is 10 % slower than worked out; what it has taken tells within a few moves where the pen is."""
    t = np.linspace(0, 60, 3000)[:, None]
    p = make_program([EMPTY, EMPTY, EMPTY, Lines.of([np.concatenate((200 + 2 * t * np.cos(t), 150 + 2 * t * np.sin(t)), axis=1)])], Settings(), arcs=False)
    f, real, first = Follow(p), 0.0, next(i for i, l in enumerate(p.lines) if l == p.lower[0])
    moves = np.flatnonzero([l.startswith(("G0 ", "G1 ")) for l in p.lines])
    f.t = real = float(p.at[first + 3])
    while real < p.seconds - 40:
        real += .02 / 1.1
        done = np.searchsorted(moves, np.searchsorted(p.at, real))
        got = f.step(.02, int(moves[min(done + 14, len(moves) - 1)]))
        assert abs(got - real) < 1.2


def test_following_starts_in_the_middle():
    p = program(40)
    f = Follow(p)
    assert abs(f.step(.02, len(p.lines) // 2) - p.at[len(p.lines) // 2]) < 4


def test_problem_is_an_exception():
    e = Problem("A", "B")
    assert isinstance(e, Exception) and (e.title, e.text) == ("A", "B")
