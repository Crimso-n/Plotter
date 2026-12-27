"""A pretend phone: the parts of Java that link/phone.py uses, with a pretend plotter on the other end of the cable."""
import os
import select
import threading
import time
from types import ModuleType
from types import SimpleNamespace as N

from fake_marlin import FakeMarlin

OUT, IN = 0, 128


class JavaException(Exception):
    pass


class Part:
    """A part of a USB device: class 2 has the settings of a serial port, class 10 the data."""

    def __init__(self, at, kind, ends):
        self.at, self.kind, self.ends = at, kind, [N(getDirection=lambda d=d: d, getMaxPacketSize=lambda: 64) for d in ends]

    def getId(self): return self.at
    def getInterfaceClass(self): return self.kind
    def getEndpointCount(self): return len(self.ends)
    def getEndpoint(self, i): return self.ends[i]


class Device:
    def __init__(self, *parts):
        self.parts = parts

    def getInterfaceCount(self): return len(self.parts)
    def getInterface(self, i): return self.parts[i]


class Phone:
    """asks: how the user answers "may this app use the cable?", None for no answer. across: how wide it is, in its own units."""

    def __init__(self, across=411):
        self.across, self.held, self.focus, self.allowed, self.asks = across, None, True, True, "yes"
        self.boards, self.marlin, self.told, self.claimed, self.open = [Device(Part(0, 3, [IN]))], None, [], 0, False     # a mouse is there too
        self.awake, self.closing, self.left, self.networks, self.net = False, None, [], ["mobile", "gone", "vpn", "home"], "free"
        self.signs = 0
        self.jnius = ModuleType("jnius")
        self.jnius.__dict__.update(JavaException=JavaException, PythonJavaClass=object, java_method=lambda _: lambda f: f, autoclass=self.find,
                                   detach=lambda: self.left.append(threading.current_thread().name))

    def find(self, name):
        return {"org.drawingrobot.Main": N(here=self), "org.drawingrobot.Keeper": N(start=self.keep, stop=lambda: self.keep(None, None)),
                "android.content.Intent": Intent, "android.app.PendingIntent": N(FLAG_IMMUTABLE=1 << 26, getBroadcast=lambda app, n, what, flags: (what, flags))}[name]

    def keep(self, app, closing):
        self.awake, self.closing = bool(app), closing

    # what Android's object for the app can do
    def getResources(self): return N(getConfiguration=lambda: N(smallestScreenWidthDp=self.across))
    def setRequestedOrientation(self, way): self.held = way
    def bars(self, colour): self.ground = colour
    def askForSign(self): self.signs += 1
    def getPackageName(self): return "org.drawingrobot"
    def hasWindowFocus(self): return self.focus
    def getSystemService(self, name): return self                       # it is all of them itself

    # the cable
    def put_in(self, **how):
        self.marlin = FakeMarlin(**how)
        self.boards.append(Device(Part(0, 2, [IN]), Part(1, 10, [OUT, IN])))
        return self.marlin

    def pull(self):
        del self.boards[1:]
        if self.marlin:
            self.marlin.close()
            self.marlin = None

    def getDeviceList(self): return N(values=lambda: N(toArray=lambda: list(self.boards)))
    def hasPermission(self, board): return self.allowed

    def requestPermission(self, board, later):
        what, flags = later
        assert what.to == self.getPackageName() and flags                # Android refuses one that others could catch or change

        def answer():
            time.sleep(.05)
            self.focus = False
            time.sleep(.1)
            self.allowed, self.focus = self.asks == "yes", True
        if self.asks:
            threading.Thread(target=answer, daemon=True).start()

    def openDevice(self, board):
        if not self.allowed:
            raise JavaException("SecurityException")
        self.file, self.open = os.open(self.marlin.name, os.O_RDWR | os.O_NOCTTY), True
        return self

    def claimInterface(self, part, force):
        self.claimed += 1
        return force

    def releaseInterface(self, part):
        self.claimed -= 1

    def close(self):
        os.close(self.file)
        self.open = False

    def controlTransfer(self, kind, request, value, index, data, n, most):
        if not self.marlin:
            return -1
        self.told += [(request, value, bytes(data))] if kind == 0x21 else []
        return n

    def bulkTransfer(self, end, data, n, most):
        if not self.marlin:
            return -1
        if end.getDirection() == OUT:
            return os.write(self.file, data[:n])
        if not select.select([self.file], [], [], most / 1000)[0]:
            return -1
        got = os.read(self.file, n) if self.marlin else b""
        data[:len(got)] = got
        return len(got)

    # the networks
    def getAllNetworks(self): return self.networks

    def getNetworkCapabilities(self, name):
        kinds = {"mobile": [0], "gone": None, "vpn": [1, 4], "home": [1]}[name]
        return kinds and N(hasTransport=kinds.__contains__)

    def bindProcessToNetwork(self, name): self.net = name


class Intent:
    def __init__(self, what):
        self.what, self.to = what, None

    def setPackage(self, name):
        self.to = name
        return self
