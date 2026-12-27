"""What an Android phone only does for Java: the plotter's USB cable, the Wi-Fi, and going on while the screen is off.

pyjnius lets Python call Java. start() comes first, from the thread that starts the program: only there it finds the app's own classes.
"""
import os
import threading
import time

from jnius import JavaException, PythonJavaClass, autoclass, detach, java_method

from .job import Problem

NAMED = False                   # there is one cable and no port to choose
LOST = (OSError, JavaException)
SETTINGS, DATA = 2, 10          # what a part of a USB device is for: here the two that a serial port has
WIFI, VPN = 1, 4                # Android's numbers for kinds of networks
PORTRAIT, LANDSCAPE = 1, 6      # and for the ways to hold it
WIDE = 360                      # a phone's window is this wide; tablets get the one for computers
app = keeper = closing = None    # the app's screen and what keeps it going (android/java in the build), and what that calls at the end


def start():
    """Before Qt starts."""
    global app, keeper, closing
    app = autoclass("org.drawingrobot.Main").here
    keeper, closing = autoclass("org.drawingrobot.Keeper"), Closing()
    across = app.getResources().getConfiguration().smallestScreenWidthDp
    if across < 600:
        os.environ["QT_SCALE_FACTOR"] = f"{across / WIDE:.4f}"
    app.setRequestedOrientation(PORTRAIT if across < 600 else LANDSCAPE)
    run = threading.Thread.run

    def run_and_leave(thread):
        try:
            run(thread)
        finally:
            detach()            # Android ends the whole program when a thread that has spoken to Java just stops
    threading.Thread.run = run_and_leave


def bars(colour):
    app.bars(colour.rgb() - 2 ** 32)                        # Java's whole numbers have a sign


# ---------- the cable

def _usb():
    return app.getSystemService("usb")


def _boards():
    """The devices on the cable that work as a serial port, as the plotter does."""
    return [d for d in _usb().getDeviceList().values().toArray() if _part(d, DATA)]


def _part(device, kind):
    return next((p for p in (device.getInterface(i) for i in range(device.getInterfaceCount())) if p.getInterfaceClass() == kind), None)


def ports():
    return []


def present(_):
    """Whether the plotter is on the cable. Quick enough to ask every second."""
    return bool(_boards())


def open_port(_, baud):
    """The cable, to be used like a port of pyserial."""
    usb, boards = _usb(), _boards()
    if not boards:
        raise Problem("No plotter found", "Put its USB cable into this phone and switch the plotter on.")
    if not usb.hasPermission(boards[0]):
        _ask(usb, boards[0])
    try:
        return Cable(usb.openDevice(boards[0]), boards[0], baud)
    except LOST:
        raise Problem("The phone can’t use the cable", "Pull it out and put it in again.") from None


def _ask(usb, board):
    """Android asks whether this app may use the cable. It has asked before if the app was opened by putting the cable in."""
    Intent, Later = autoclass("android.content.Intent"), autoclass("android.app.PendingIntent")
    name = app.getPackageName()
    usb.requestPermission(board, Later.getBroadcast(app, 0, Intent(name + ".CABLE").setPackage(name), Later.FLAG_IMMUTABLE))
    begin, asked, answered = time.monotonic(), False, None
    while not usb.hasPermission(board):
        now, here = time.monotonic(), app.hasWindowFocus()
        asked = asked or not here                           # the question lies over the app
        answered = (answered or now) if asked and here else None
        if now - begin > (60 if asked else 5) or answered and now - answered > 1:
            raise Problem("The phone keeps the cable to itself", "Try again, and tap OK when it asks about the USB device.")
        time.sleep(.05)


class Cable:
    def __init__(self, usb, board, baud):
        if usb is None:
            raise OSError("not opened")
        data = _part(board, DATA)
        settings = _part(board, SETTINGS) or data
        ends = [data.getEndpoint(i) for i in range(data.getEndpointCount())]
        self._usb, self._parts = usb, (settings, data)
        self._in = next(e for e in ends if e.getDirection())
        self._out = next(e for e in ends if not e.getDirection())
        self._rest = b""
        # one packet at a time: a larger piece could be lost when the time is up before all of it is there
        self._packet = bytearray(self._in.getMaxPacketSize())
        for p in self._parts:
            if not usb.claimInterface(p, True):
                usb.close()
                raise OSError("taken")
        self._tell(0x20, 0, baud.to_bytes(4, "little") + bytes([0, 0, 8]))      # 8 bits, no parity, 1 stop bit
        self._tell(0x22, 3)                                 # somebody listens: before that the plotter says nothing

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def _tell(self, what, value, data=b""):
        self._usb.controlTransfer(0x21, what, value, self._parts[0].getId(), data, len(data), 1000)

    def _take(self, most):
        """One packet, or nothing after so many ms."""
        begin = time.monotonic()
        n = self._usb.bulkTransfer(self._in, self._packet, len(self._packet), most)
        if n < 0 and time.monotonic() - begin < most * .0008:                   # not because the time was up
            if self._usb.controlTransfer(0x80, 0, 0, 0, bytearray(2), 2, 200) < 0:
                raise OSError("pulled out")
            time.sleep(.01)
        return bytes(self._packet[:max(n, 0)])

    @property
    def in_waiting(self):
        return len(self._rest)

    def read(self, n):
        self._rest = self._rest or self._take(50)
        out, self._rest = self._rest[:n], self._rest[n:]
        return out

    def write(self, data):
        if self._usb.bulkTransfer(self._out, data, len(data), 5000) != len(data):
            raise OSError("not taken")

    def reset_input_buffer(self):
        self._rest, end = b"", time.monotonic() + 1
        while self._take(20) and time.monotonic() < end:
            pass

    def close(self):
        self._tell(0x22, 0)
        for p in self._parts:
            self._usb.releaseInterface(p)
        self._usb.close()


# ---------- the rest

class Closing(PythonJavaClass):
    """Java calls it when the app is wiped away while it draws, and then waits a moment for the pen to go up."""
    __javainterfaces__ = ["java/lang/Runnable"]
    stop = None

    @java_method("()V")
    def run(self):
        if self.stop:
            self.stop()


def keep_going(stop):
    """Android soon halts an app that isn't on the screen, unless it shows in the status bar that it has something to do."""
    closing.stop = stop
    if stop:
        keeper.start(app, closing)
    else:
        keeper.stop()


def ask_for_sign():
    """From Android 13 on the phone shows that only if the person allows it."""
    app.askForSign()


def use_wifi():
    """A Wi-Fi without internet, like the plotter's own, is one that Android would rather not use: tell it to."""
    net = app.getSystemService("connectivity")
    for n in net.getAllNetworks():
        kind = net.getNetworkCapabilities(n)
        if kind and kind.hasTransport(WIFI) and not kind.hasTransport(VPN):
            return net.bindProcessToNetwork(n)
    net.bindProcessToNetwork(None)
