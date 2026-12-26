"""What is being drawn and how, the finished drawing, and the drawing under way. The pages show this and change it."""
import re
from copy import deepcopy
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from ..core.documents import open_text
from ..core.hand import Hand, write
from ..core.lines import EMPTY
from ..core.picture import open_picture, samples
from ..core.program import DOWN, make_program
from ..core.settings import Settings
from ..core.styles import DETAIL, Style, trace
from ..link.follow import Follow
from ..link.usb import UsbJob
from ..link.wifi import WifiJob
from .sheet_view import Drawing
from .worker import Tracer

RUNNING = ("connecting", "copying", "drawing", "pausing", "paused", "lost", "stopping")


def clock(seconds):
    """1 h 28 min, 24 min, 40 s"""
    if seconds < 59.5:
        return f"{max(0, round(seconds))} s"
    m = round(seconds / 60)
    return f"{m // 60} h {m % 60} min" if m >= 60 else f"{m} min"


def metres(mm):
    m = mm / 1000
    return f"{m:.0f} m" if m >= 9.95 else f"{m:.1f} m"


class Work(QObject):
    changed = Signal()                      # what is drawn, how, or the settings
    traced = Signal()                       # there is a new drawing, or none
    told = Signal()                         # the plotter is at another point of its work
    _state = Signal(object, str, object)

    def __init__(self, path=None):
        super().__init__()
        self.path = path                    # where the settings are kept; None: nowhere
        self.settings = Settings.load(path) if path else Settings()
        self.source = "picture"
        self.picture, self.sample = None, -1
        self.text, self.text_name, self.hand, self.page, self.pages = "", "text", Hand("cursive", 11, .5, 1.6, 1), 0, 1
        self.style, self.detail = Style(), {k: v[2] for k, v in DETAIL.items()}
        self.drawing, self.trouble = None, ""
        self.tracer, self._kept, self._asked = Tracer(), (None, None), None
        self.tracer.ready.connect(self._ready)
        self.tracer.failed.connect(self._failed)
        self.job = self.plotted = self.follow = None        # the job, the drawing it draws, and where its pen is
        self.looking = False                # over Wi-Fi: only asked so far whether the plotter is drawing
        self.held = -1                      # the slot whose pen may still be in the holder after a stop
        self.problem = None
        self._state.connect(self._told)

    # ----- what to draw

    def open(self, path):
        """Any file this program can draw. Raises PictureError or DocumentError."""
        if Path(path).suffix.lower() in (".docx", ".doc", ".txt", ".md", ".pdf"):
            text = open_text(path)
            self.source, self.page = "text", 0
            self.text_name = Path(path).stem
            self.type(text)
        else:
            self.show_picture(open_picture(path))

    def show_picture(self, picture, sample=-1):
        self.source, self.picture, self.sample = "picture", picture, sample
        if picture.style:
            self.style = replace(self.style, mode=picture.style)
        self._again()

    def show_sample(self, i):
        self.show_picture(samples()[i], i)

    def type(self, text):
        self.text = text
        self._again()

    def show_source(self, source):
        if source != self.source:
            self.source = source
            self._again()

    @property
    def title(self):
        """A name for files."""
        name = {"picture": self.picture.name if self.picture else "drawing", "text": self.text_name}[self.source]
        return re.sub(r'[\\/:*?"<>|]', "", re.sub(r"\.(jpe?g|png|webp|gif|bmp|tiff?|heic)$", "", name, flags=re.I)).strip() or "drawing"

    # ----- how to draw it

    def set_style(self, **new):
        self.style = replace(self.style, **new)
        self._again()

    def set_detail(self, n):
        self.detail[self.style.scale()] = int(n)
        self._again()

    def set_hand(self, **new):
        self.hand = replace(self.hand, **new)
        self._again()

    def set_page(self, n):
        self.page = n
        self._again()

    def set(self, **new):
        """Change settings, keep them, and work the drawing out again."""
        for k, v in new.items():
            setattr(self.settings, k, v)
        self.save()
        self._again()

    def save(self):
        if self.path:
            try:
                self.settings.save(self.path)
            except OSError:
                pass                        # a full or read-only disk: the settings hold until the program ends

    # ----- the drawing

    @property
    def something(self):
        return self.picture is not None if self.source == "picture" else bool(self.text.strip())

    @property
    def busy(self):
        return self.tracer.busy

    @property
    def usable(self):
        """Whether there is a drawing with lines in it."""
        return self.drawing is not None and self.drawing.program.strokes > 0

    def _again(self):
        """Work the drawing out again if anything it depends on is different."""
        s, style, sheet = deepcopy(self.settings), replace(self.style), self.settings.sheet()
        style.detail = self.detail[style.scale()]
        rack = s.rack()
        pens = tuple((p.color, p.width, p.strength, o) for p, o in zip(rack.pens, rack.on))
        if self.source == "picture":
            what, how = self.picture, (id(self.picture), tuple(vars(style).items()), sheet, pens)
        else:
            what, how = self.text, (self.text, self.hand, self.style.pen, sheet, tuple(rack.on))
        hand, page = self.hand, self.page
        moving = tuple(getattr(s, k) for k in ("dock", "spacing", "slide", "swap_speed", "draw_speed", "travel_speed", "acceleration", "pen_up",
                                               "pen_down", "servo_wait", "y_switch"))
        wish = how, page, moving, tuple((p.name, p.color, p.width, p.strength) for p in rack.pens)
        if not self.something:
            self.tracer.drop()
            self._asked = self.drawing = None
            self.trouble = ""
            self.changed.emit()
            self.traced.emit()
            return
        if wish == self._asked:
            self.changed.emit()
            return
        self._asked = wish

        def work(check):
            kept, result = self._kept
            if kept != how:
                if self.source == "picture":
                    result = trace(what.sampler(sheet.w, sheet.h, style.fit, style.contrast), sheet, rack, style, check, what)
                else:
                    result = write(what, hand, sheet, check)
                self._kept = how, result
            if isinstance(what, str):
                n = min(page, len(result) - 1)
                job = [EMPTY] * 4
                if n >= 0:
                    job[rack.one(style.pen)] = result[n]
                return Drawing(make_program(job, s, check=check), s), max(1, len(result)), max(0, n)
            return Drawing(make_program(result, s, check=check), s), 1, 0

        self.tracer.ask(work)
        self.changed.emit()

    def _ready(self, result):
        self.drawing, self.pages, self.page = result
        self.trouble = ""
        self.traced.emit()

    def _failed(self, error):
        self.drawing, self._asked = None, None
        self.trouble = "This one can’t be drawn. " + ("It needs more memory than this computer has free: move Smallest detail to the left."
                                                      if isinstance(error, MemoryError) else f"The program ran into a problem: {type(error).__name__}: {error}")
        self.traced.emit()

    def order(self, drawing=None, seconds=None):
        """The pens in the order they draw as (name, colour, metres), and how many of them are done after so many seconds."""
        d = drawing or self.drawing
        if d is None:
            return [], 0
        g, pens = d.program, d.settings.rack().pens
        ends = []
        for q in range(4):
            i = (g.slot == q) & (g.kind == DOWN)
            if i.any():
                ends.append((float(g.t[i].max()), q))
        ends.sort()
        return ([(pens[q].name, pens[q].color, metres(g.drawn[q])) for _, q in ends],
                len(ends) if seconds is None else sum(t <= seconds for t, _ in ends))

    # ----- plotting

    @property
    def running(self):
        return self.job is not None and not self.looking and self.job.state in RUNNING

    @property
    def place(self):
        """How the plotter is reached, for people to read."""
        s = self.settings
        return s.port if s.link == "usb" else s.host

    def start(self):
        self.held, self.problem, self.plotted = -1, None, self.drawing
        self.follow = Follow(self.drawing.program)
        self._go(self._job(False))

    def attach(self):
        """Over Wi-Fi the plotter draws by itself: pick up a drawing that is still going on."""
        if self.settings.link == "wifi" and self.usable and not (self.job and self.job.alive):
            self.plotted, self.follow = self.drawing, Follow(self.drawing.program)
            self._go(self._job(True), True)

    def _job(self, attach):
        s, g = self.settings, self.drawing.program
        tell = lambda state, problem: self._state.emit(job[0], state, problem)
        job = []                            # so tell() knows which job it is about
        job.append(UsbJob(s.port, g, tell, s.baud) if s.link == "usb" else WifiJob(s.host, g, tell, attach))
        return job[0]

    def _go(self, job, looking=False):
        if self.looking:
            self.job.leave()
        self.job, self.looking = job, looking
        job.start()

    def _told(self, job, state, problem):
        if job is not self.job:
            return
        if self.looking:
            if state == "connecting":
                return
            self.looking = False
            if state in ("idle", "failed"):
                self.job = None
                return
        if state in ("stopped", "failed"):
            self.held = self.follow.program.position(self.follow.t)[2] if self.follow.t > 0 else -1
            self.problem = problem
        self.told.emit()

    def forget(self):
        """Back from a finished or failed job to getting ready."""
        if self.looking:
            self.job.leave()
        self.job = self.plotted = self.follow = self.problem = None
        self.looking = False
        self.told.emit()
