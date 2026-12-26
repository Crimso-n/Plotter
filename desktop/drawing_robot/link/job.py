"""What drawing over USB and over Wi-Fi have in common."""
import threading
from queue import SimpleQueue


class Problem(Exception):
    """title: what is wrong. text: what to do about it."""

    def __init__(self, title, text=""):
        super().__init__(title)
        self.title, self.text = title, text


class Stopped(Exception):
    """The user stopped it before it drew anything."""


class Job:
    """A drawing on its way to the plotter, in its own thread.

    tell(state, problem) is called from that thread. States: connecting, copying (Wi-Fi), drawing, pausing, paused, lost (no contact,
    trying again), stopping, stopped, done, failed, idle (nothing to follow).
    """

    def __init__(self, program, tell):
        self.program, self._tell = program, tell
        self.state, self.problem = "", None
        self.line = -1                                      # the last line of the program that the plotter has taken
        self.progress = 0.0                                 # how much of the file is on the plotter, 0 to 1
        self._asks, self._bell = SimpleQueue(), threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self):
        self._set("connecting")
        self._thread.start()
        return self

    def pause(self):
        self._ask("pause")

    def resume(self):
        self._ask("resume")

    def stop(self):
        self._ask("stop")

    def leave(self):
        """Nobody follows it any more. The plotter goes on."""
        self._ask("leave")

    def wait(self, seconds=None):
        self._thread.join(seconds)

    @property
    def alive(self):
        return self._thread.is_alive()

    def _ask(self, what):
        self._asks.put(what)
        self._bell.set()

    def _asked(self):
        """What the user asked for since the last time, oldest first."""
        while not self._asks.empty():
            yield self._asks.get()

    def _set(self, state, problem=None):
        if (state, problem) != (self.state, self.problem):
            self.state, self.problem = state, problem
            self._tell(state, problem)

    def _run(self):
        try:
            self._work()
        except Stopped:
            self._set("stopped")
        except Problem as e:
            self._set("failed", e)
        except Exception as e:                              # never end without a word
            self._set("failed", Problem("The drawing stopped", f"Something went wrong in the program: {type(e).__name__}: {e}"))
