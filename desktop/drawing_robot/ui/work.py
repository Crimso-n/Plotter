"""What is being drawn and how, the finished drawing, and the drawing under way. The pages show this and change it."""
import re
from copy import deepcopy
from dataclasses import replace
from pathlib import Path

import numpy as np
from PySide6.QtCore import QObject, QTimer, Signal

from ..core.documents import open_text
from ..core.hand import Hand, write
from ..core.lines import EMPTY
from ..core.maps import Ground, Map, Terrain, open_route, trace_map
from ..core.models import Solid, open_model, picture, trace_model
from ..core.picture import Picture, open_picture, samples
from ..core.program import DOWN, make_program
from ..core.settings import Settings
from ..core.shapes import starter, trace_shapes
from ..core.styles import DETAIL, Style, trace
from ..link.follow import Follow
from ..link.usb import UsbJob
from ..link.wifi import WifiJob
from .sheet_view import Drawing
from .worker import Tracer

TEXTS, MODELS, ROUTES = (".docx", ".doc", ".txt", ".md", ".pdf"), (".stl", ".obj"), (".gpx", ".kml", ".kmz", ".tcx", ".fit")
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
    seen = Signal()                         # there is a new picture of the model
    traced = Signal()                       # there is a new drawing, or none
    told = Signal()                         # the plotter is at another point of its work
    _state = Signal(object, str, object)

    def __init__(self, path=None):
        super().__init__()
        self.path = path                    # where the settings are kept; None: nowhere
        self.settings = Settings.load(path) if path else Settings()
        self.source = "picture"             # picture, text, model, map or shapes
        self.picture, self.sample = None, -1
        self.text, self.text_name, self.hand, self.page, self.pages = "", "text", Hand("cursive", 11, .5, 1.6, 1), 0, 1
        self.style, self.detail = Style(), {k: v[2] for k, v in DETAIL.items()}
        self.model, self.model_sample, self.turn, self.solid = None, -1, (0, 0, 0), Solid()
        self.shaded = None                  # a picture of the model as it is turned now
        self.map, self.map_sample, self.terrain, self.step = None, -1, Terrain(), 0         # step: m between two lines, as it suits the ground
        self.chosen = 0                     # the shape whose measures can be changed
        self.gripped = self._loose = False  # something is held with the mouse; it was, and its drawing is not there yet
        self.drawing, self.trouble = None, ""
        self.tracer, self._kept, self._asked, self._ground = Tracer(), (None, None), None, (None, None)
        self.tracer.ready.connect(self._ready)
        self.tracer.failed.connect(self._failed)
        self.shader, self._shading = Tracer(patient=True), None
        self.shader.ready.connect(self._shaded)
        self._late = QTimer(self, singleShot=True, interval=1000)
        self._late.timeout.connect(self.save)
        self.job = self.plotted = self.follow = None        # the job, the drawing it draws, and where its pen is
        self.looking = False                # over Wi-Fi: only asked so far whether the plotter is drawing
        self.held = -1                      # the slot whose pen may still be in the holder after a stop
        self.problem = None
        self._state.connect(self._told)

    # ----- what to draw

    def open(self, path):
        """Any file this program can draw. Raises an error that says in plain words what is wrong with it."""
        kind = Path(path).suffix.lower()
        if kind in TEXTS:
            text = open_text(path)
            self.source, self.page = "text", 0
            self.text_name = Path(path).stem
            self.type(text)
        elif kind in MODELS:
            self.show_model(open_model(path))
        elif kind in ROUTES:
            route = open_route(path)
            self.show_map(replace(route, picture=self.map.picture) if self.map else route)
        elif self.source == "map":
            self.use_terrain(open_picture(path))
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
            if source == "shapes" and self.settings.shapes is None:
                self.settings.shapes = [starter(self.settings.sheet(), self.settings.rack().one(0))]
            self._again()

    def show_model(self, model, sample=-1):
        self.source, self.model, self.model_sample, self.turn, self.shaded = "model", model, sample, model.turn, None
        self._again()

    def turn_to(self, turn):
        """Degrees around X, Y and Z."""
        self.turn = tuple(v if abs(v) <= 180 else (v + 180) % 360 - 180 for v in turn)
        self._again()

    def show_map(self, map, sample=-1):
        self.source, self.map, self.map_sample, self.terrain = "map", map, sample, replace(self.terrain, step=0)
        self._again()

    def use_terrain(self, picture):
        """The hills of the map come from this picture, or, with None, no longer from one."""
        if picture or len(self.map.route):
            self.map = replace(self.map or Map(picture.name, np.zeros((0, 3))), picture=picture)
        else:
            self.map = None
        self.terrain = replace(self.terrain, step=0)
        self._again()

    @property
    def title(self):
        """A name for files."""
        name = {"text": self.text_name, "shapes": "shapes"}.get(self.source) or getattr(getattr(self, self.source), "name", "drawing")
        name = re.sub(r"\.(jpe?g|png|webp|gif|bmp|tiff?|heic|stl|obj|gpx|km[lz]|tcx)$", "", name, flags=re.I)
        return re.sub(r'[\\/:*?"<>|]', "", name).strip() or "drawing"

    # ----- shapes

    @property
    def shapes(self):
        return self.settings.shapes or []

    @property
    def shape(self):
        """The chosen one."""
        return self.shapes[self.chosen] if self.shapes else None

    def choose_shape(self, i):
        self.chosen = i
        self.changed.emit()

    def add_shape(self, shape):
        self._draw([*self.shapes, shape], len(self.shapes))

    def drop_shape(self):
        self._draw(self.shapes[:self.chosen] + self.shapes[self.chosen + 1:], self.chosen - 1)

    def set_shape(self, **new):
        """Change the chosen one. Its middle stays on the sheet."""
        s, sheet = replace(self.shape, **new), self.settings.sheet()
        s = replace(s, x=min(max(0, s.x), sheet.w), y=min(max(0, s.y), sheet.h))
        self._draw([*self.shapes[:self.chosen], s, *self.shapes[self.chosen + 1:]], self.chosen)

    def _draw(self, shapes, chosen):
        self.settings.shapes, self.chosen = shapes, max(0, chosen)
        self._late.start()
        self._again()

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

    def set_solid(self, **new):
        self.solid = replace(self.solid, **new)
        self._again()

    def set_terrain(self, **new):
        self.terrain = replace(self.terrain, **new)
        self._again()

    def set_page(self, n):
        self.page = n
        self._again()

    def set(self, **new):
        """Change settings, keep them, and work the drawing out again."""
        old = self.settings.sheet()
        for k, v in new.items():
            setattr(self.settings, k, v)
        self._refit(old)
        self.save()
        self._again()

    def reset(self):
        """All settings as they were at first. The pens and the shapes stay."""
        old, self.settings = self.settings, Settings()
        for k in ("library", "slots", "on", "shapes"):
            setattr(self.settings, k, getattr(old, k))
        self._refit(old.sheet())
        self.set()

    def _refit(self, old):
        """The shapes go along to another sheet."""
        new = self.settings.sheet()
        if (old.w, old.h) != (new.w, new.h) and self.shapes:
            self.settings.shapes = [s.refit(old, new) for s in self.shapes]

    def save(self):
        self._late.stop()
        if self.path:
            try:
                self.settings.save(self.path)
            except OSError:
                pass                        # a full or read-only disk: the settings hold until the program ends

    # ----- the drawing

    @property
    def something(self):
        return bool(self.text.strip()) if self.source == "text" else bool(getattr(self, self.source))

    @property
    def busy(self):
        return self.tracer.busy

    @property
    def usable(self):
        """Whether there is a drawing with lines in it."""
        return self.drawing is not None and self.drawing.program.strokes > 0

    @property
    def by_hand(self):
        """Whether to show the thing itself: it is being turned, moved or changed with the mouse, or its new drawing is not there yet."""
        return self.gripped or self._loose and self.busy

    def grip(self, on):
        """The mouse takes hold of something, or lets it go. Its drawing is worked out after that."""
        if on != self.gripped:
            self.gripped = on
            self._loose = self._loose or on
            self.turn = self.turn if on else tuple(round(v) for v in self.turn)
            self._again()

    def _plan(self, sheet, rack):
        """What the lines depend on, and a function that works them out: for each page the lines of the four pens."""
        pens = tuple((p.color, p.width, p.strength, on) for p, on in zip(rack.pens, rack.on))
        if self.source == "picture":
            p, style = self.picture, replace(self.style, detail=self.detail[self.style.scale()])
            return (p, tuple(vars(style).items()), pens), lambda check: [
                trace(p.sampler(sheet.w, sheet.h, style.fit, style.contrast), sheet, rack, style, check, p)]
        if self.source == "text":
            text, hand, pen = self.text, self.hand, rack.one(self.style.pen)
            return (text, hand, pen), lambda check: [[l if q == pen else EMPTY for q in range(4)] for l in write(text, hand, sheet, check)]
        if self.source == "model":
            model, turn, solid = self.model, self.turn, self.solid
            return (model, turn, solid, pens), lambda check: [trace_model(model, turn, solid, sheet, rack, check)]
        if self.source == "map":
            map, how = self.map, self.terrain

            def lines(check):
                if self._ground[0] != (map, sheet):
                    self._ground = (map, sheet), Ground(map, sheet, check)
                return [trace_map(map, how, sheet, rack, check, self._ground[1])]
            return (map, how, pens), lines
        shapes = tuple(self.shapes)
        return (shapes, pens), lambda check: [trace_shapes(shapes, rack, check)]

    def _again(self):
        """Work the drawing out again if anything it depends on is different."""
        if self.source == "model" and self.model:
            self._shade()
        if self.gripped:
            self.changed.emit()
            return
        if not self.something:
            self.tracer.drop()
            self._put_away()
            self._asked = self.drawing = None
            self.trouble = ""
            self.changed.emit()
            self.traced.emit()
            return
        s, source, page = deepcopy(self.settings), self.source, self.page
        sheet, rack = s.sheet(), s.rack()
        what, lines = self._plan(sheet, rack)
        how = source, sheet, what
        moving = tuple(getattr(s, k) for k in ("dock", "spacing", "slide", "swap_speed", "draw_speed", "travel_speed", "acceleration", "pen_up",
                                               "pen_down", "servo_wait", "y_switch"))
        wish = how, page, moving, tuple((p.name, p.color, p.width, p.strength) for p in rack.pens)
        if wish == self._asked:
            self.changed.emit()
            return
        self._put_away()
        self._asked = wish

        def work(check):
            kept, pages = self._kept
            if kept != how:
                pages = lines(check) or [[EMPTY] * 4]
                self._kept = how, pages
            n = min(page, len(pages) - 1)
            return Drawing(make_program(pages[n], s, check=check), s), len(pages), n, self._ground[1].step if source == "map" else 0

        self.tracer.ask(work)
        self.changed.emit()

    def _ready(self, result):
        self.drawing, self.pages, self.page, self.step = result
        self.trouble, self._loose = "", self.gripped
        self.traced.emit()

    def _shade(self):
        """A picture of the model as it is turned now: at first and while it is being turned a quick one, then a fine one."""
        model, turn, sheet, quick = want = self.model, self.turn, self.settings.sheet(), self.gripped or self.shaded is None
        if want != self._shading:
            self._shading = want
            self.shader.ask(lambda check: (want, picture(model, turn, sheet, .8 if quick else 2, quick)))

    def _shaded(self, result):
        (model, _, _, quick), image = result
        if model is self.model:
            self.shaded = Picture(model.name, image)
            self.seen.emit()
            if quick and not self.gripped:
                self._shade()

    def _failed(self, error):
        self.drawing, self._asked, self._loose = None, None, False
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

    def _put_away(self):
        """Something else is drawn from now on: a job that is over was for what was there before."""
        if self.job and not self.running and not self.looking:
            self.job = self.plotted = self.follow = None

    def forget(self):
        """Back from a finished or failed job to getting ready."""
        if self.looking:
            self.job.leave()
        self.job = self.plotted = self.follow = self.problem = None
        self.looking = False
        self.told.emit()
