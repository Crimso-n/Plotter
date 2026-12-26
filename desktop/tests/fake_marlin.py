"""A pretend plotter on a pseudo terminal, which takes lines and answers "ok" the way Marlin does.

As a program: fake_marlin.py LINK SECONDS [FAST]  makes LINK point to it (for Wine: prefix/dosdevices/com5) and prints what it gets.
FAST: draw in real time, that many times faster; left out: answer at once.
"""
import math
import os
import pty
import re
import select
import sys
import threading
import time
import tty


class FakeMarlin:
    def __init__(self, fast=0, answers=True, on_line=None):
        self.master, self.slave = pty.openpty()
        tty.setraw(self.master)
        tty.setraw(self.slave)
        self.name = os.ttyname(self.slave)
        self.fast, self.answers, self.on_line = fast, answers, on_line
        self.lines, self.most, self.queue, self.x, self.y, self.f = [], 0, [], 0.0, 0.0, 1000.0
        self.open, self.hold, self.halted, self.quick = True, threading.Event(), False, 0
        self.hold.set()
        self.lock, self.more = threading.Lock(), threading.Event()
        self.threads = [threading.Thread(target=f, daemon=True) for f in (self._read, self._work)]
        for t in self.threads:
            t.start()

    def say(self, text):
        try:
            os.write(self.master, text.encode() + b"\n")
        except OSError:
            pass

    def _read(self):
        buf = b""
        while self.open:
            try:
                if not select.select([self.master], [], [], .01)[0]:
                    continue
                buf += os.read(self.master, 4096)
            except (OSError, ValueError):
                return
            *lines, buf = buf.split(b"\n")
            for l in lines:
                l = l.decode().strip()
                if not l:
                    continue
                if l == "M410":                         # handled the moment it is read
                    self.quick += 1
                    if self.queue and self.queue[0].startswith("G28"):
                        self.kill("Homing Failed")
                with self.lock:
                    self.lines.append(l)
                    self.queue.append(l)
                    self.most = max(self.most, len(self.queue))
                self.more.set()

    def kill(self, why):
        self.halted = True
        self.say("echo:" + why)
        self.say("Error:Printer halted. kill() called!")

    def _work(self):
        while self.open:
            if not self.queue:
                self.more.wait(.05)
                self.more.clear()
                continue
            l = self.queue[0]
            self.hold.wait()
            if self.on_line:
                self.on_line(self, l)
            self._take(l)
            if self.halted or not self.answers:
                while self.open and (self.halted or not self.answers):
                    time.sleep(.01)
                continue
            with self.lock:
                self.queue.pop(0)
            if l == "M115":
                self.say("FIRMWARE_NAME:Marlin 2.1.2.5 (pretend)\nCap:EMERGENCY_PARSER:1")
            self.say("ok")

    def _take(self, l):
        w = {k: float(v) for k, v in re.findall(r"([A-Z])(-?\d+(?:\.\d+)?)", l)}
        cmd, wait = l.split()[0], 0
        if cmd in ("G0", "G1", "G2", "G3"):
            x, y, self.f = w.get("X", self.x), w.get("Y", self.y), w.get("F", self.f)
            wait = math.hypot(x - self.x, y - self.y) / self.f * 60
            self.x, self.y = x, y
        elif cmd == "G4":
            wait = w["P"] / 1000
        elif cmd == "M280" and w.get("S", -1) >= 0:
            wait = .3
        if self.fast and wait:
            quick, end = self.quick, time.time() + wait / self.fast
            while time.time() < end and quick == self.quick and self.open:
                time.sleep(min(.01, max(0, end - time.time())))

    def close(self):
        """Pull the cable."""
        self.open = False
        self.hold.set()
        for t in self.threads:                          # else it would read what the next one gets under the same number
            if t is not threading.current_thread():
                t.join()
        for fd in (self.master, self.slave):
            try:
                os.close(fd)
            except OSError:
                pass


if __name__ == "__main__":
    link, seconds = sys.argv[1], float(sys.argv[2])
    m = FakeMarlin(fast=float(sys.argv[3]) if len(sys.argv) > 3 else 0, on_line=lambda m, l: print(l, flush=True))
    if os.path.lexists(link):
        os.remove(link)
    os.symlink(m.name, link)
    time.sleep(seconds)
