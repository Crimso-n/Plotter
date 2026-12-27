"""Shared helpers for the tests: the reference files recorded from the web page, and ways to compare lines."""
import base64
import gzip
import json
import sys
import traceback
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))


def fixture(name):
    return json.loads(gzip.decompress((HERE / "fixtures" / f"{name}.json.gz").read_bytes()))


def pixels(entry):
    """[nx, ny, base64 rgb] -> uint8 array (ny, nx, 3)."""
    nx, ny, data = entry
    return np.frombuffer(base64.b64decode(data), np.uint8).reshape(ny, nx, 3)


def bits(data, nx):
    return np.frombuffer(base64.b64decode(data), np.uint8).reshape(-1, nx)


def lines(entry):
    """Recorded lines -> list of (n, 2) arrays in mm."""
    v = np.cumsum(np.frombuffer(base64.b64decode(entry["p"]), "<i4").reshape(-1, 2), axis=0) / 1000
    return np.split(v, np.cumsum(entry["n"])[:-1]) if entry["n"] else []


def recorded_sample(cells):
    """A sample() that hands out the pixels the page read, by grid size."""
    have = {(c[0], c[1]): pixels(c) for c in cells}

    def sample(nx, ny):
        return have[nx, ny]
    return sample


def same_lines(got, want, tol=0.02):
    """Same lines in the same order, every point within tol mm."""
    assert len(got) == len(want), f"{len(got)} lines, expected {len(want)}"
    for i, (a, b) in enumerate(zip(got, want)):
        assert len(a) == len(b), f"line {i}: {len(a)} points, expected {len(b)}"
        d = np.abs(np.asarray(a) - b).max() if len(b) else 0
        assert d <= tol, f"line {i} is {d:.3f} mm off"


def same_set(got, want, tol=0.02):
    """Same lines in any order and either direction (a tie between two equally near lines may go the other way)."""
    assert len(got) == len(want), f"{len(got)} lines, expected {len(want)}"

    def rows(ls):
        out = []
        for l in ls:
            l = np.asarray(l)
            a, b = l[0], l[-1]
            out.append((l if (round(a[0], 1), round(a[1], 1)) <= (round(b[0], 1), round(b[1], 1)) else l[::-1]))
        return out
    a, b = rows(got), rows(want)
    ends = np.array([[*l[0], *l[-1], len(l)] for l in b])
    free = np.ones(len(b), bool)
    for i, l in enumerate(a):
        for q in (l, l[::-1]):
            d = np.abs(ends[:, :4] - [*q[0], *q[-1]]).max(axis=1) + 1e3 * (ends[:, 4] != len(q)) + 1e6 * ~free
            j = int(d.argmin())
            if d[j] <= tol:
                break
        assert d[j] <= tol, f"line {i} from {l[0]} to {l[-1]} has no partner (nearest {d[j]:.3f})"
        assert np.abs(q - b[j]).max() <= tol, f"line {i} differs along the way"
        free[j] = False


def away(p, line):
    """How far each point of p is from a line, at its nearest place."""
    a, d = line[:-1], np.diff(line, axis=0)
    v = p[:, None] - a
    t = np.clip((v * d).sum(axis=2) / np.maximum((d * d).sum(axis=1), 1e-12), 0, 1)
    return np.hypot(*np.moveaxis(v - t[..., None] * d, 2, 0)).min(axis=1)


def same_drawing(got, want, exact=.9, worst=1.0):
    """Nearly all lines equal. Where two points are equally good to the last digit the page may have kept the other one, so a few
    lines may run up to `worst` mm beside theirs."""
    got, want = [np.asarray(l) for l in got], [np.asarray(l) for l in want]
    assert len(got) == len(want), f"{len(got)} lines, expected {len(want)}"
    box = np.array([[*l.min(axis=0), *l.max(axis=0)] for l in want])
    off = []
    for l in got:
        near = np.flatnonzero(np.abs(box - [*l.min(axis=0), *l.max(axis=0)]).max(axis=1) <= worst)
        off.append(min([max(away(l, want[j]).max(), away(want[j], l).max()) for j in near], default=np.inf))
    off = np.array(off)
    assert off.max() <= worst, f"line {off.argmax()} is {off.max():.2f} mm off"
    assert (off < .002).mean() >= exact, f"only {(off < .002).sum()} of {len(off)} lines are equal"


def off(got, want, tol=.05):
    """How much of the way along some lines is further than tol from every line of the others: 0 to 1."""
    from drawing_robot.core.lines import Lines
    from drawing_robot.core.parts import close_to, finer
    got, want = (l if isinstance(l, Lines) else Lines.of([np.asarray(q) for q in l]) for l in (got, want))
    if not len(got) or not len(want):
        return float(len(got) > 0)
    return float((~close_to(want, tol, finer(got, .5).points)).mean())


@pytest.fixture(autouse=True)
def no_hidden_errors(monkeypatch):
    """Qt goes on after an error in what it calls, so a test would not notice."""
    seen = []
    monkeypatch.setattr(sys, "excepthook", lambda *error: seen.append(error))
    yield
    assert not seen, "".join(traceback.format_exception(*seen[0]))


@pytest.fixture
def fx():
    return fixture


@pytest.fixture
def phone(tmp_path, monkeypatch):
    """The window on a phone, with its .device for fingers."""
    import tour
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
    monkeypatch.chdir(tmp_path)
    before = QApplication.instance().doubleClickInterval() if QApplication.instance() else 400
    w = tour.start(size=(360, 640))
    w.device = QTest.createTouchDevice()
    yield w
    if w.over:
        w.over.close_it()
    w.close()
    tour.as_phone(False)
    QApplication.setDoubleClickInterval(before)
