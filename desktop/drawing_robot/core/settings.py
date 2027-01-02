"""Everything the program remembers, kept in one JSON file."""
import json
import os
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from .pens import Pen, Rack, default_library
from .shapes import Shape
from .sheet import PAPERS, RackPlace, Sheet

# name: (lowest, highest, step)
RANGES = {
    "pen_up": (0, 180, 5), "pen_down": (0, 180, 5), "servo_wait": (0, 1000, 50),
    "dock": (5, 18, 1), "spacing": (25, 60, 1), "slide": (-30, 30, 1), "swap_speed": (5, 50, 5),
    "teeth": (10, 40, 2), "draw_speed": (10, 100, 5), "travel_speed": (30, 200, 10), "acceleration": (200, 1500, 100),
}
CHOICES = {
    "theme": ("light", "dark"), "paper": tuple(PAPERS), "turn": ("cw", "ccw"), "microsteps": (8, 16, 32),
    "y_switch": ("front", "back"), "link": ("usb", "wifi"), "play_speed": (1, 2, 5, 25, 100),
    "baud": (57600, 115200, 250000, 500000, 1000000),
}


@dataclass
class Settings:
    theme: str = "light"
    paper: str = "A3"
    portrait: bool = False
    turn: str = "cw"
    library: list = field(default_factory=default_library)
    slots: list = field(default_factory=lambda: ["c", "m", "y", "k"])
    on: list = field(default_factory=lambda: [True] * 4)
    pen_up: float = 90
    pen_down: float = 30
    servo_wait: float = 150
    dock: float = 12
    spacing: float = 45
    slide: float = -15
    swap_speed: float = 15
    teeth: int = 20
    microsteps: int = 16
    draw_speed: float = 40
    travel_speed: float = 120
    acceleration: float = 800
    y_switch: str = "front"
    link: str = "usb"
    port: str = "COM5"
    baud: int = 115200
    host: str = "esp3d.local"
    play_speed: int = 1
    show_travel: bool = False
    autoplay: bool = True
    shapes: list | None = None            # what was drawn with shapes; None: nothing yet
    window: str = ""                      # where the window was, in Qt's own words

    @property
    def steps_per_mm(self):
        return 200 * self.microsteps / (self.teeth * 2)

    def pen(self, pen_id):
        return next((p for p in self.library if p.id == pen_id), self.library[0])

    def rack(self):
        return Rack([self.pen(i) for i in self.slots], self.on)

    def place(self):
        return RackPlace(self.dock, self.spacing)

    def sheet(self):
        return Sheet(self.paper, self.portrait, self.turn)

    def save(self, path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        new = path.with_suffix(".new")
        new.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=1), encoding="utf8")
        os.replace(new, path)                 # so a crash half way never leaves half a file

    @classmethod
    def load(cls, path):
        """Saved settings. What cannot be used is left at its default, and a damaged file is kept beside it as *.damaged.json."""
        path, s = Path(path), cls()
        try:
            text = path.read_text(encoding="utf8")
        except (OSError, UnicodeDecodeError):
            return s
        try:
            data = json.loads(text)
        except ValueError:
            data = None
        ok = isinstance(data, dict)
        for f in fields(cls) if ok else ():
            if f.name in data:
                ok &= s._take(f.name, data[f.name])
        if not ok:
            try:
                path.with_suffix(".damaged.json").write_text(text, encoding="utf8")
            except OSError:
                pass
        return s

    def _take(self, name, v):
        """Use a saved value; False if it is not even the right kind."""
        try:
            if name == "library":
                pens = [Pen.read(p) for p in v]
                if not pens:
                    return False
                self.library = pens
                self.slots = [i if any(p.id == i for p in pens) else pens[0].id for i in self.slots]
            elif name == "shapes":
                self.shapes = None if v is None else [Shape.read(d) for d in v]
            elif name == "slots":
                if len(v) != 4 or not all(isinstance(i, str) for i in v):
                    return False
                self.slots = [self.pen(i).id for i in v]
            elif name == "on":
                if len(v) != 4 or not any(v):
                    return False
                self.on = [bool(i) for i in v]
            elif name in RANGES:
                lo, hi, _ = RANGES[name]
                if isinstance(v, bool) or not isinstance(v, (int, float)):
                    return False
                if lo <= v <= hi:
                    setattr(self, name, v)
            elif name in CHOICES:
                if v in CHOICES[name] and type(v) is type(getattr(self, name)):
                    setattr(self, name, v)
            elif type(v) is not type(getattr(self, name)):
                return False
            else:
                setattr(self, name, v)
            return True
        except (TypeError, ValueError):
            return False
