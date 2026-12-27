"""Drawing over the USB cable: the lines go straight to Marlin.

Marlin answers "ok" to every line it has taken. A few lines wait for theirs at any time, so its queue never runs dry or over.
"""
import sys
import time
from collections import deque

from .awake import awake
from .job import Job, Problem, Stopped

if sys.platform == "android":
    from . import phone as system
else:
    from . import ports as system

BAUD = 115200
WAITING = 4                     # lines without an "ok"; the plotter has room for 16
ANSWER = 8                      # seconds to wait for its first answer; it needs a few after switching on
PATIENCE = 20                   # seconds without a word before it counts as gone; a busy plotter speaks every 2


def test(port, baud=BAUD):
    """Raises a Problem if no plotter answers there."""
    job = UsbJob(port, None, lambda state, problem: None, baud)
    with system.open_port(port, baud) as p:
        try:
            job._greet(p)
        except system.LOST:
            raise Problem("The plotter was disconnected", "Check the cable and the power.") from None


class UsbJob(Job):
    def __init__(self, port, program, tell, baud=BAUD):
        super().__init__(program, tell)
        self.port, self.baud = port, baud
        self._todo = [(n, c) for n, l in enumerate(program.lines if program else ()) if (c := l.split(";")[0].strip())]
        self._rest, self._last = b"", ""

    def _work(self):
        with system.open_port(self.port, self.baud) as port, awake(self.stop):
            try:
                self._greet(port)
                self._draw(port)
            except system.LOST:
                if self.state == "stopping":
                    return self._set("stopped")
                raise Problem("The plotter was disconnected", "Its cable or power came loose and the drawing stopped. Lift the pen off the paper.") from None

    def _greet(self, port):
        """Make sure that something answers before the drawing starts."""
        port.reset_input_buffer()
        port.write(b"\nM115\n")                             # the empty line ends whatever another program left half sent
        end = time.monotonic() + ANSWER
        while time.monotonic() < end:
            if "stop" in self._asked():
                raise Stopped
            lines = self._read(port)
            for i, l in enumerate(lines):
                if l.startswith("FIRMWARE_NAME") and any(x.startswith("ok") for x in lines[i:]):
                    return
                if l.startswith("FIRMWARE_NAME"):
                    end = time.monotonic() + ANSWER
                    while time.monotonic() < end:
                        if any(x.startswith("ok") for x in self._read(port)):
                            return
        raise Problem(f"Nothing answers on {self.port}" if system.NAMED else "The plotter doesn’t answer",
                      "Check that the plotter has power" + (", or choose another port." if system.NAMED else "."))

    def _read(self, port):
        """The complete lines that came in; waits a moment for the first."""
        self._rest += port.read(port.in_waiting or 1)
        *lines, self._rest = self._rest.split(b"\n")
        return [l.decode("ascii", "replace").strip() for l in lines]

    def _draw(self, port):
        todo, own, waiting, i, heard = self._todo, deque(), deque(), 0, time.monotonic()
        self._set("drawing")
        while True:
            for what in self._asked():
                if what == "stop":
                    return self._halt(port, len(waiting))
                if what == "pause" and self.state == "drawing":
                    self._set("pausing")
                    own += ["M400", *self.program.lift]     # after the moves it has already taken
                elif what == "resume" and self.state in ("pausing", "paused"):
                    if i and self.program.is_down(todo[i - 1][0]):
                        own += self.program.lower
                    self._set("drawing")
            out = []
            while len(waiting) < WAITING and (own or (self.state == "drawing" and i < len(todo))):
                if own:
                    n, text = None, own.popleft()
                else:
                    n, text = todo[i]
                    i += 1
                out.append(text)
                waiting.append(n)
            if out:
                port.write(("\n".join(out) + "\n").encode("ascii"))
            elif not waiting:
                if self.state == "pausing":
                    self._set("paused")
                elif self.state == "drawing":
                    return self._set("done")
                heard = time.monotonic()
            for l in self._read(port):
                heard = time.monotonic()
                if l.startswith("ok"):
                    n = waiting.popleft() if waiting else None
                    if n is not None:
                        self.line = n
                else:
                    self._listen(l)
            if waiting and time.monotonic() - heard > PATIENCE:
                raise Problem("The plotter stopped answering", "Check its power and cable, and lift the pen off the paper.")

    def _listen(self, l):
        """Anything it says besides "ok"."""
        if l == "start":
            raise Problem("The plotter restarted", "The drawing stopped. Check the power supply, then start again from the beginning.")
        if l.startswith("Error:") and ("halted" in l or "kill" in l):
            if "Homing" in self._last:
                raise Problem("The plotter didn’t find its corner", "It never reached one of the end switches. Check both switches and their wires, then switch it off and on.")
            raise Problem("The plotter stopped itself", f"It says: {self._last or l[6:].strip()}. Switch it off and on before you try again.")
        if l.startswith("echo:") and "busy" not in l:
            self._last = l[5:].strip()

    def _halt(self, port, waiting):
        """Stop at once. The plotter acts on M410 the moment it arrives, even with moves still waiting."""
        self._set("stopping")
        own = ["M410", *self.program.lift, "M84"]
        port.write(("\n".join(own) + "\n").encode("ascii"))
        waiting, end = waiting + len(own), time.monotonic() + 3
        while waiting > 0 and time.monotonic() < end:
            for l in self._read(port):
                if l.startswith("ok"):
                    waiting -= 1
                try:
                    self._listen(l)
                except Problem:                             # stopped while homing, it switches itself off
                    return self._set("stopped", Problem("Stopped", "Switch the plotter off and on before the next drawing."))
        self._set("stopped")
