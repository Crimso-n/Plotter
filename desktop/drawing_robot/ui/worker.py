"""Working out drawings beside the window, so it never freezes."""
import threading
import traceback

from PySide6.QtCore import QObject, Signal

from ..core.styles import Cancelled


class Tracer(QObject):
    """Does one piece of work at a time in a thread of its own. A newer wish makes it drop the older one, unless it is patient:
    then it ends what it has begun, so that there is something new to see all the time."""
    ready = Signal(object)                  # the result of the newest wish
    failed = Signal(object)                 # it ended with this error
    _done = Signal(int, object, object)

    def __init__(self, patient=False):
        super().__init__()
        self._patient = patient
        self._newest = self._shown = 0
        self._wish = None
        self._bell = threading.Condition()
        self._done.connect(self._deliver)   # arrives in the window's own thread
        threading.Thread(target=self._run, daemon=True).start()

    def ask(self, work):
        """work(check) returns the result; it calls check() now and then, which ends it when a newer wish is there."""
        with self._bell:
            self._newest += 1
            self._wish = self._newest, work
            self._bell.notify()

    def drop(self):
        """Forget what was asked for."""
        with self._bell:
            self._newest += 1
            self._shown, self._wish = self._newest, None

    @property
    def busy(self):
        return self._shown != self._newest

    def _run(self):
        while True:
            with self._bell:
                while self._wish is None:
                    self._bell.wait()
                (n, work), self._wish = self._wish, None

            def check():
                if n != self._newest and not self._patient:
                    raise Cancelled

            try:
                result, error = work(check), None
            except Cancelled:
                continue
            except Exception as e:
                traceback.print_exc()
                result, error = None, e
            try:
                self._done.emit(n, result, error)
            except RuntimeError:            # the window is gone
                return

    def _deliver(self, n, result, error):
        if n == self._newest or self._patient and n > self._shown:
            self._shown = n
            if error is None:
                self.ready.emit(result)
            else:
                self.failed.emit(error)
