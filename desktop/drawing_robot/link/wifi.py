"""Drawing over Wi-Fi: the file goes to the storage of the plotter's Wi-Fi board (ESP3D), which then draws it by itself."""
import http.client
import json
import re
import socket
import sys
from urllib.parse import quote

from .job import Job, Problem, Stopped

NAME = "drawing.gcode"
EVERY = .7                      # seconds between two looks at how far it is
ROOM = 3_500_000                # bytes a drawing may have
UNITS = {"B": 1, "KB": 1024, "MB": 1024 ** 2, "GB": 1024 ** 3}


def clean(host):
    """The address out of what someone typed or pasted."""
    host = re.sub(r"^\s*\w+://", "", host)
    return re.split(r"[/?#\s]", host.strip())[0] or "esp3d.local"


def _size(text):
    m = re.search(r"([\d.]+)\s*(B|KB|MB|GB)", str(text or ""), re.I)
    return float(m[1]) * UNITS[m[2].upper()] if m else 0


def _mb(size):
    return f"{size / 1e6:.1f} MB"


def test(host):
    """Raises a Problem if no plotter answers there."""
    WifiJob(host, None, lambda state, problem: None)._command("[ESP701]")


class WifiJob(Job):
    """attach: do not send anything, only follow what the plotter is drawing now, if anything.

    known: the plotter draws this program, so `line` is right; part: how much of the file it has taken, 0 to 1.
    """

    def __init__(self, host, program, tell, attach=False):
        super().__init__(program, tell)
        self.host, self._attach, self._where, self.known, self.part = clean(host), attach, None, not attach, 0.0

    # ---- talking to the board

    def _connect(self, timeout):
        if sys.platform == "android" and self.state != "drawing":
            from .phone import use_wifi
            use_wifi()
        if self._where is None:                             # look the name up once: a .local name can take a second every time
            name, _, port = self.host.partition(":")
            found = socket.getaddrinfo(name, int(port or 80), type=socket.SOCK_STREAM)
            found.sort(key=lambda a: a[0] != socket.AF_INET)
            self._where = found[0][4][:2]
        return http.client.HTTPConnection(*self._where, timeout=timeout)

    def _get(self, path, timeout=8):
        try:
            c = self._connect(timeout)
            try:
                c.request("GET", path, headers={"Host": self.host})
                r = c.getresponse()
                text = r.read().decode("utf8", "replace")
            finally:
                c.close()
        except (OSError, http.client.HTTPException, ValueError):
            raise self._far() from None
        if not 200 <= r.status < 300:
            raise self._far()
        return text

    def _far(self):
        return Problem(f"Can’t reach the plotter at {self.host}", "Check it’s on the same Wi-Fi.")

    def _command(self, text, timeout=8):
        return self._get("/command?cmd=" + quote(text, safe=""), timeout)

    def _commands(self, *texts):
        for t in texts:
            self._command(t)

    # ---- the drawing

    def _work(self):
        if not self._attach:
            self._send(self.program.text().encode("ascii", "replace"))
        self._follow()

    def _send(self, data):
        if len(data) > ROOM:
            raise Problem("This job is too big for the plotter’s storage", f"It has {_mb(len(data))} of {_mb(ROOM)}. Lower the detail.")
        if re.match(r"\s*(processing|pause)", self._command("[ESP701]"), re.I):
            raise Problem("The plotter is still drawing", "Send again when it has finished.")
        try:
            j = json.loads(self._get("/files?path=%2F"))
        except ValueError:
            j = {}
        if isinstance(j, dict) and j.get("total"):
            old = sum(_size(f.get("size")) for f in j.get("files") or [] if f.get("name") == NAME)
            free = _size(j["total"]) - _size(j.get("used")) + old
            if len(data) > free - 16384:
                raise Problem("Not enough space on the plotter", f"The job is {_mb(len(data))} and {_mb(max(0, free))} is free.")
        self._set("copying")
        self._upload(data)
        answer = self._command(f"[ESP700]/{NAME}").strip()
        if answer != "ok":
            raise Problem("The plotter couldn’t start the job", f"It says: {answer}.")

    def _upload(self, data):
        mark = "----DrawingRobot7f3a"
        head = (f'--{mark}\r\nContent-Disposition: form-data; name="/{NAME}S"\r\n\r\n{len(data)}\r\n--{mark}\r\nContent-Disposition: form-data; '
                f'name="myfile[]"; filename="/{NAME}"\r\nContent-Type: text/plain\r\n\r\n').encode()
        body = head + data + f"\r\n--{mark}--\r\n".encode()
        try:
            c = self._connect(8)                            # a transfer that stands still for 8 seconds has failed
            try:
                c.putrequest("POST", "/files?path=%2F", skip_host=True)
                for k, v in (("Host", self.host), ("Content-Type", f"multipart/form-data; boundary={mark}"), ("Content-Length", str(len(body)))):
                    c.putheader(k, v)
                c.endheaders()
                for i in range(0, len(body), 8192):
                    if "stop" in self._asked():
                        raise Stopped
                    c.send(body[i:i + 8192])
                    self.progress = min(1.0, (i + 8192) / len(body))
                c.sock.settimeout(20)                       # it may still be writing
                r = c.getresponse()
                text = r.read().decode("utf8", "replace").strip()
            finally:
                c.close()
        except (OSError, http.client.HTTPException):
            if self.progress:
                raise Problem("The plotter stopped the upload", "Check its storage, then try again.") from None
            raise self._far() from None
        try:
            text = json.loads(text)["status"]
        except (ValueError, KeyError, TypeError):
            text = text or f"HTTP {r.status}"
        if not 200 <= r.status < 300:
            raise Problem("The plotter refused the upload", f"It says: {text}.")
        if text != "ok":
            raise Problem("The plotter couldn’t save the job", f"It says: {text}.")

    def _follow(self):
        while self._look():
            self._bell.wait(EVERY * (3 if self.state == "lost" else 1))
            self._bell.clear()
            for what in self._asked():
                if what == "stop":
                    return self._halt()
                if what == "leave":
                    return
                try:
                    if what == "pause" and self.state in ("drawing", "lost"):
                        self._look()                        # how far it is right now decides whether the pen is down
                        self._command("[ESP701]action=PAUSE")
                        self._set("pausing")
                        self._commands("M400", *self.program.lift)
                        self._set("paused")
                    elif what == "resume" and self.state in ("pausing", "paused"):
                        if self.known and self.program.is_down(self.line):
                            self._commands(*self.program.lower)
                        self._command("[ESP701]action=RESUME")
                        self._set("drawing")
                except Problem:
                    self._set("lost")

    def _look(self):
        """Ask how far it is. False when there is nothing more to follow."""
        fresh = self._attach and self.state == "connecting"
        try:
            text = self._command("[ESP701]json", 5)
        except Problem:
            self._set("idle" if fresh else "lost")
            return not fresh
        try:
            j = json.loads(text)
            data, status = j["data"], j.get("status")
        except (ValueError, KeyError, TypeError):
            data, status = text.strip(), ""
        if status == "error" and not fresh:
            code = data.get("code", "?") if isinstance(data, dict) else data
            raise Problem("The plotter stopped", f"It reports error {code}.")
        if isinstance(data, dict) and "processing" in str(data.get("status")):
            total, taken = int(data.get("total") or 0), int(data.get("processed") or 0)
            if fresh:
                self.known = total == len(self.program.text())
            self.part = taken / total if total else 0.0
            if self.known:
                self.line = max(self.line, self.program.line_of_byte(taken) - 1)
            self._set("drawing")
        elif str(data).lower().startswith("pause"):
            self._set("paused")
        elif not str(data).lower().startswith("processing"):
            self._set("idle" if fresh else "done")
            return False
        return True

    def _halt(self):
        self._set("stopping")
        try:
            self._commands("[ESP701]action=ABORT", "M410", *self.program.lift, "M84")
        except Problem:
            raise Problem("Couldn’t reach the plotter to stop it", "Switch it off, or use Quick Stop on its own page.") from None
        self._set("stopped")
