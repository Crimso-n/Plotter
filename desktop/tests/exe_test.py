"""Uses the finished .exe the way a person would, under Wine: opens a picture, looks at the other tabs and the settings, clicks through the steps, plots on a
pretend COM5 and closes it. What it draws must be what the program run from its source would draw.

Run it after build_exe.sh:  python tests/exe_test.py FOLDER_FOR_PICTURES     (WIN: the folder build_exe.sh works in)
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
WIN = Path(os.environ.get("WIN") or HERE.parents[1] / ".build" / "win").resolve()
PREFIX, PYTHON = WIN / "prefix", WIN / "py/tools/python.exe"
EXE = HERE.parent / "dist" / "Drawing Robot.exe"


def drawn(lines, down):
    """What a program draws with its pen at the angle `down`, pen by pen: the moves at the rack, and between them the lines, in any order and either way round. (Of two
    lines equally near, Windows and Linux may round to a different one.)"""
    out, now, points, at = [], Counter(), [], ""
    for l in lines:
        if " X-" in l:                                      # at the rack
            if now:
                out.append(now)
                now = Counter()
            out.append(l)
        elif l.startswith("M280") and not l.endswith("S-1"):
            if points:
                now[tuple(sorted(points))] += 1
            points = [at] if l.endswith(f" S{down:g}") else []
        if l[:3] in ("G0 ", "G1 ", "G2 ", "G3 "):
            at = " ".join(w for w in l.split() if w[0] in "XY")
            if points:
                points.append(at)
    return out


def windows(path):
    """A Linux path the way Wine shows it."""
    return "Z:" + str(path).replace("/", "\\")


# ----- this part is run by the Windows version of Python

def drive(exe, picture, shots, seconds):
    """Starts the .exe and clicks on it. Prints what it sees as JSON lines."""
    import ctypes
    from ctypes import wintypes

    from PIL import ImageGrab
    u, say = ctypes.windll.user32, lambda **k: print(json.dumps(k), flush=True)

    def window(title="Drawing Robot", most=40):
        end = time.time() + most
        while time.time() < end:
            if h := u.FindWindowW(None, title):
                if u.IsWindowVisible(h):
                    return h
            time.sleep(.05)
        ImageGrab.grab().save(f"{shots}\\no window.png")
        raise SystemExit(f"no window called {title}")

    def place(h):
        r, p = wintypes.RECT(), wintypes.POINT(0, 0)
        u.GetClientRect(h, ctypes.byref(r))
        u.ClientToScreen(h, ctypes.byref(p))
        return p.x, p.y, r.right, r.bottom

    def click(x, y, wait=.6):
        """x, y in the window; negative: from the right or the bottom."""
        a, b, w, h = place(main)
        u.SetCursorPos(a + (x if x >= 0 else w + x), b + (y if y >= 0 else h + y))
        time.sleep(.05)
        u.mouse_event(2, 0, 0, 0, 0)
        time.sleep(.05)
        u.mouse_event(4, 0, 0, 0, 0)
        time.sleep(wait)

    def key(code, wait=.4):
        u.keybd_event(code, 0, 0, 0)
        u.keybd_event(code, 0, 2, 0)
        time.sleep(wait)

    def shot(name):
        a, b, w, h = place(main)
        ImageGrab.grab((a, b, a + w, b + h)).save(f"{shots}\\{name}.png")

    def title():
        t = ctypes.create_unicode_buffer(200)
        u.GetWindowTextW(main, t, 200)
        return t.value
    began = time.time()
    p = subprocess.Popen([exe, picture], creationflags=8)   # detached: no console, as after a double click
    main = window()
    say(started=round(time.time() - began, 1), place=place(main))
    time.sleep(3)
    shot("1 image")
    click(160, 237)                                         # "Open a picture…": Windows' own window for files
    u.FindWindowW.restype = wintypes.HWND
    files = window("Open a picture", 10)
    say(dialog=bool(files))
    key(0x1B, .8)                                           # Escape
    for name, tab, sample in (("a model", 160, 118), ("a map", 215, 55), ("shapes", 270, None)):
        click(tab, 160)
        if sample:
            click(sample, 346, 1)
        shot(f"1 {name}")
    click(50, 160)                                          # back to the picture
    click(-66, 34)                                          # Settings, This app
    click(290, 420)
    shot("1 settings")
    click(505, 475)                                         # "Read the licences": the packed file opens in Windows' editor
    text = window("licences.txt - Notepad", 15)
    say(licences=bool(text))
    u.PostMessageW(text, 0x10, 0, 0)                        # close it
    time.sleep(.6)
    click(700, 560, .2)
    key(0x1B)
    click(160, -46)                                         # the main button is in the same place on every step
    time.sleep(1.5)
    shot("2 style")
    click(160, -46, 1.5)
    shot("3 preview")
    click(-108, -48, 3)                                     # 100×
    shot("3 faster")
    click(580, 34, .1)                                      # + twice, then Fit
    click(580, 34, .5)
    shot("3 zoomed")
    click(634, 34)
    click(160, -46, 1.5)
    shot("4 plot")
    click(160, -46, 2)
    shot("5 plotting")
    say(title=title())
    end = time.time() + seconds
    while "%" in title() and time.time() < end:
        time.sleep(.1)
    time.sleep(1)
    shot("6 done")
    say(title=title())
    u.PostMessageW(main, 0x0010, 0, 0)                      # the X in the corner
    try:
        say(code=p.wait(15))
    except subprocess.TimeoutExpired:
        p.kill()
        say(code="did not close")


# ----- and this one by the Linux one

def main(shots):
    import tour
    from fake_marlin import FakeMarlin
    shots = Path(shots).resolve()
    shots.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp())
    picture = folder / "š č ž.png"
    shutil.copy(HERE.parent / "drawing_robot/assets/samples/poster.png", picture)
    # what it has to send
    w = tour.start()
    w.open(str(picture))
    assert tour.wait(tour.finished(w.work))
    want = [c for l in w.work.drawing.program.lines if (c := l.split(";")[0].strip())]
    seconds, down = w.work.drawing.program.seconds, w.work.settings.pen_down
    w.close()

    r, wr = os.pipe()
    screen = subprocess.Popen(["Xvfb", "-displayfd", str(wr), "-screen", "0", "1920x1080x24", "-ac", "-nolisten", "tcp"], pass_fds=(wr,), stderr=subprocess.DEVNULL)
    display = ":" + os.read(r, 20).decode().strip()
    env = {"HOME": os.environ["HOME"], "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "DISPLAY": display, "WINEPREFIX": str(PREFIX), "WINEARCH": "win64",
           "WINEDEBUG": "-all", "WINEDLLOVERRIDES": "winemenubuilder.exe=d;mscoree=d;mshtml=d", "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}
    quiet = {"env": env, "stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    settings = PREFIX / "drive_c/users/root/AppData/Local/Drawing Robot"
    port = PREFIX / "dosdevices/com5"
    plotter, helpers, out = None, [], []
    try:
        for f in ("settings.json", "log.txt"):              # as on a PC that never had the program
            if (settings / f).exists():
                (settings / f).unlink()
        helpers.append(subprocess.Popen(["wine", "explorer.exe", "/desktop=shell,1920x1080"], **quiet))
        for what in ([r"HKLM\HARDWARE\DEVICEMAP\SERIALCOMM", "/v", r"\Device\Serial5", "/d", "COM5"], [r"HKCR\.txt", "/ve", "/d", "txtfile"]):
            subprocess.run(["wine", "reg", "add", *what, "/f"], timeout=60, **quiet)                   # a PC has both, a new Wine neither
        plotter = FakeMarlin(fast=seconds / 6)
        if os.path.lexists(port):
            os.unlink(port)
        os.symlink(plotter.name, port)
        p = subprocess.Popen(["wine", str(PYTHON), windows(HERE / "exe_test.py"), "drive", windows(EXE), windows(picture), windows(shots), "60"],
                             env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        watch = threading.Timer(170, p.kill)
        watch.start()
        for l in p.stdout:                                  # Wine's helpers keep the pipe open, so there is no end to wait for
            out.append(l)
            if '"code"' in l or l.startswith("no window"):
                break
        watch.cancel()
    finally:
        got = plotter.lines[:] if plotter else []
        if plotter:
            plotter.close()
        if os.path.islink(port):
            os.unlink(port)
        subprocess.run(["wineserver", "-k"], timeout=20, **quiet)
        for h in helpers:
            h.wait(10)
        screen.terminate()
    print("".join(out))
    seen = {}
    for l in out:
        if l.startswith("{"):
            seen.update(json.loads(l))
    start = next((i for i, l in enumerate(got) if l == want[0]), 0)
    got = got[start:]
    same = drawn(got, down) == drawn(want, down)
    print(f"{len(got)} commands came, {len(want)} expected;", "the same drawing" if same else "NOT the same drawing")
    log = settings / "log.txt"
    print(log.read_text("utf8")[-1500:] if log.exists() else "nothing went wrong inside")
    kept = json.loads((settings / "settings.json").read_text("utf8")) if (settings / "settings.json").exists() else {}
    assert same and len(got) == len(want) and seen.get("code") == 0 and seen.get("dialog") and seen.get("licences") and not log.exists() and kept.get("window")
    print("all as it should be")


if __name__ == "__main__":
    drive(*sys.argv[2:5], float(sys.argv[5])) if sys.argv[1] == "drive" else main(sys.argv[1])
