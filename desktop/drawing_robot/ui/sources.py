"""What the column shows for each kind of thing to draw: on the Image step what it is, on the Style step how it is drawn."""
from dataclasses import replace

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QFontMetricsF, QImage, QPalette, QPixmap
from PySide6.QtWidgets import QApplication, QPlainTextEdit, QWidget

from ..core import maps, models, shapes
from ..core.hand import GAP, SIZE
from ..core.picture import ASSETS, samples
from ..core.styles import DETAIL
from . import theme
from .controls import NONE, Key, Link, Number, Pager, PenDots, Row, Rows, Segments, Slider, Text, Thumbs, Tile, Titled, Toggle
from .theme import box, either, font, painting


def unit(unit, places=None, plus=""):
    """How to show a number. places: this many after the point; plus: put before numbers over nothing."""
    return lambda v: (plus if v > 0 else "") + (f"{v:g}" if places is None else f"{v:.{places}f}").replace("-", "−") + unit


def percent(v):
    return f"{v * 100:.0f} %"


def look(name, words, file):
    return name, words, ASSETS / "looks" / f"{file}.png"


def thumbs(things):
    return Thumbs("Samples", [(t.name, QPixmap(str(ASSETS / "thumbs" / f"{t.name.lower()}.png"))) for t in things])


class Part:
    """The parts of the column for one kind of thing to draw, on one step.

    less: (part, gap above it, whether it is only as wide as it needs to be); more: those behind More options. bound: sliders and pens by
    the name of what they set.
    """
    HEAD, BACK = "", "All styles"           # above the parts; the way back from More options
    NOTHING = ""                            # what to do when there is nothing to draw

    def __init__(self, work, ask=None):
        self.work, self.ask = work, ask
        self.less, self.more, self.bound, self.further = [], [], {}, False
        self.build()

    def build(self):
        """Make the parts."""

    def set(self, **new):
        """The user wants this."""

    def refresh(self):
        """Show what is chosen now. Returns the parts that make no difference now."""
        return ()

    def name(self):
        """Above More options."""
        return self.HEAD

    def put(self, stack, more=False):
        for part in self.more if more else self.less:
            stack.add(*part)

    def show(self, on, more=False):
        """on: whether this kind of thing is drawn now."""
        idle = self.refresh() if on else ()
        self.further = any(p not in idle for p, *_ in self.more)
        for parts, there in ((self.less, not more), (self.more, more)):
            for p, *_ in parts:
                p.setVisible(on and there and p not in idle)

    def add(self, part, gap, fit=False, more=False):
        (self.more if more else self.less).append((part, gap, fit))
        return part

    def drop_too(self):
        if not theme.touch:
            self.add(Text("Or drop one on the sheet."), 8)

    def slider(self, key, name, low, high, step, show, ticks=0, gap=16, more=False):
        s = self.bound[key] = self.add(Slider(name, low, high, step, show, ticks), gap, more=more)
        s.changed.connect(lambda: self.set(**{key: s.value}))
        return s

    def pens(self, key, name="Pen", gap=16):
        p = self.bound[key] = self.add(PenDots(name), gap)
        p.changed.connect(lambda i: self.set(**{key: i}))
        return p

    def show_pens(self, **chosen):
        s = self.work.settings
        for key, pen in chosen.items():
            self.bound[key].show_pens(s.rack().pens, s.on, s.rack().one(pen) if pen >= 0 else -1)


# ---------- pictures

def thumb(picture):
    """A small picture for the samples, sharp on any screen."""
    im, part = picture.on_paper(62, 44, False)
    from PIL import Image
    im = im.resize((248, 176), Image.Resampling.HAMMING, box=part)
    return QPixmap.fromImage(QImage(im.tobytes(), 248, 176, 744, QImage.Format.Format_RGB888).copy())


class PictureChoice(Part):
    FILES = "Open a picture", "Pictures (*.jpg *.jpeg *.png *.webp *.gif *.bmp *.tif *.tiff)"

    def build(self):
        self.open = self.add(Key("Open a picture…", icon="open"), 24)
        self.open.clicked.connect(lambda: self.ask(*self.FILES))
        self.drop_too()
        self.add(Text("Samples", "label"), 24)
        self.thumbs = self.add(Thumbs("Samples", [(p.name, thumb(p)) for p in samples()]), 8)
        self.thumbs.changed.connect(self.work.show_sample)

    def refresh(self):
        self.thumbs.choose(self.work.sample)
        return ()


class PictureStyle(Part):
    HEAD, NOTHING = "Choose a style", "The picture is blank or very faint: try more contrast or another style."
    STYLES = (("contour", "Contour", "Outlines, filled with lines"), ("line", "Line art", "Follows each drawn line once"),
              ("notes", "Notes", "For a photo of a written page"), ("pixel", "Pixel", "Squares filled with lines"), ("circles", "Circles", "Dots made of spirals"))

    def build(self):
        self.styles = self.add(Rows("Drawing style", [look(n, d, k) for k, n, d in self.STYLES]), 7)
        self.styles.changed.connect(lambda i: self.set(mode=self.STYLES[i][0]))
        self.colours = self.add(Segments("Colours", ["All pens", "One pen"]), 19)
        self.colours.changed.connect(lambda i: self.set(colour=not i))
        self.pens("pen", gap=12)
        self.detail = self.add(Slider("Smallest detail", 0, 1, 1, self._detail), 16)
        self.detail.changed.connect(self.work.set_detail)
        self.slider("contrast", "Contrast", 0, 1.5, .1, percent, 15, 24, True)
        self.slider("ink", "Ink", .5, 1.5, .1, percent, 10, 24, True)
        self.outlines = [self.add(Text("Outlines", "label"), 24, more=True), self.add(Segments("Outlines", ["Black", "Coloured"]), 8, more=True)]
        self.outlines[1].changed.connect(lambda i: self.set(own_outlines=bool(i)))
        self.edges = self.add(Toggle("Edge lines", "Also draws faint edges"), 24, more=True)
        self.edges.changed.connect(lambda on: self.set(edges=on))

    def set(self, **new):
        self.work.set_style(**new)

    def name(self):
        return next(n for k, n, _ in self.STYLES if k == self.work.style.mode)

    def _detail(self, v):
        mm = self.work.settings.sheet().w / max(1, v)
        return f"{mm:.1f} mm" if mm >= .95 else f"{mm:.2f} mm"

    def refresh(self):
        w, style = self.work, self.work.style
        self.styles.choose([k for k, _, _ in self.STYLES].index(style.mode))
        self.colours.choose(int(not style.colour))
        self.show_pens(pen=style.pen)
        low, high, _ = DETAIL[style.scale()]
        self.detail.range(low, high, max(1, (high - low) // 36), 9)
        self.detail.set(w.detail[style.scale()])
        self.bound["contrast"].set(style.contrast)
        self.bound["ink"].set(style.ink)
        self.outlines[1].choose(int(style.own_outlines))
        self.edges.set(style.edges)
        alone = style.mode in ("line", "notes")             # these two always use one pen
        colour = style.colour and not alone
        return (*((self.colours,) if alone else ()), *((self.bound["pen"],) if colour else (self.bound["ink"],)),
                *(() if colour and style.mode == "contour" else (*self.outlines, self.edges)))


# ---------- text

class Typing(QPlainTextEdit):
    """A field for a page of text."""
    bleed = NONE

    def __init__(self, name):
        super().__init__()
        self.setAccessibleName(name)
        self.setFrameShape(QPlainTextEdit.Shape.NoFrame)
        self.setFont(font(either(13, 15), 400))
        self.setTabChangesFocus(True)
        self.document().setDocumentMargin(0)
        self.restyle()

    def keyPressEvent(self, e):
        if theme.touch:
            QApplication.inputMethod().commit()             # its own keyboard may be in the middle of a word when keys come from another
        super().keyPressEvent(e)

    def restyle(self):
        pal = QPalette(self.palette())
        for role, colour in ((QPalette.ColorRole.Base, theme.now.surface), (QPalette.ColorRole.Text, theme.now.ink), (QPalette.ColorRole.Highlight, theme.now.blue),
                             (QPalette.ColorRole.HighlightedText, theme.now.on_blue)):
            pal.setColor(role, colour)
        self.setPalette(pal)
        self.verticalScrollBar().setStyleSheet(theme.sheet(theme.BAR))


class Paper(QWidget):
    """The frame around Typing. On a phone it grows with the text, so that only the column scrolls."""
    bleed = NONE

    def __init__(self, inner, high):
        super().__init__()
        self.inner, self.high = inner, high
        inner.setParent(self)
        inner.ring = self
        if theme.touch:
            inner.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            inner.document().documentLayout().documentSizeChanged.connect(self.updateGeometry)

    def sizeHint(self):
        lines = self.inner.document().size().height() if theme.touch else 0
        return QSize(272, max(self.high, round(lines * QFontMetricsF(self.inner.font()).lineSpacing()) + 24))

    def resizeEvent(self, _):
        self.inner.setGeometry(12, 8, self.width() - 16, self.height() - 16)

    def paintEvent(self, _):
        with painting(self) as p:
            box(p, 0, 0, self.width(), self.height(), theme.now.surface, 4, theme.now.edge)


class TextChoice(Part):
    FILES = "Open a Word or text file", "Text (*.docx *.txt *.md)"

    def build(self):
        self.open = self.add(Key("Open a Word or text file…", icon="open"), 24)
        self.open.clicked.connect(lambda: self.ask(*self.FILES))
        self.add(Text("Or type it here", "label"), 24)
        self.typing = Typing("The text to write")
        self.add(Paper(self.typing, 190), 8)
        self.typing.textChanged.connect(self._typed)
        self.late = QTimer(self.typing, singleShot=True, interval=200)
        self.late.timeout.connect(lambda: self.work.type(self.typing.toPlainText()))
        self.add(Text("Start a line with # for a heading, or with 1. or - for a list."), 8)

    def _typed(self):
        if self.typing.toPlainText() != self.work.text:
            self.late.start()

    def refresh(self):
        if self.work.text != self.typing.toPlainText() and not self.late.isActive():
            self.typing.setPlainText(self.work.text)
        return ()


class TextStyle(Part):
    HEAD, NOTHING = "Choose the handwriting", "Write something on the Image step."
    FONTS = (("cursive", "Cursive", "Joined letters"), ("print", "Print", "Separate letters"))

    def build(self):
        self.fonts = self.add(Rows("Handwriting", [look(n, d, k) for k, n, d in self.FONTS]), 7)
        self.fonts.changed.connect(lambda i: self.set(font=self.FONTS[i][0]))
        self.slider("size", "Letter size", *SIZE, 1, unit(" mm"), 12, 19)
        self.slider("gap", "Line spacing", *GAP, .1, unit("×", 1), 16)
        self.slider("mess", "Messiness", 0, 1, .1, percent, 10)
        self.pens("pen")
        self.pager = self.add(Pager("page"), 8)
        self.pager.changed.connect(self.work.set_page)
        self.again = self.add(Key("New handwriting"), 24)
        self.again.clicked.connect(lambda: self.set(seed=self.work.hand.seed + 1))
        self.add(Text("Writes the same text a little differently."), 8)

    def set(self, **new):
        self.work.set_style(**new) if "pen" in new else self.work.set_hand(**new)

    def refresh(self):
        w = self.work
        self.fonts.choose([k for k, _, _ in self.FONTS].index(w.hand.font))
        for key in ("size", "gap", "mess"):
            self.bound[key].set(getattr(w.hand, key))
        self.show_pens(pen=w.style.pen)
        self.pager.show_at(w.page, w.pages, f"Page {w.page + 1} of {w.pages}")
        return () if w.pages > 1 else (self.pager,)


# ---------- 3D models

class ModelChoice(Part):
    FILES = "Open a 3D model", "3D models (*.stl *.obj)"

    def build(self):
        self.open = self.add(Key("Open a 3D model…", icon="open"), 24)
        self.open.clicked.connect(lambda: self.ask(*self.FILES))
        self.drop_too()
        self.add(Text("Samples", "label"), 24)
        self.thumbs = self.add(thumbs(models.models()), 8)
        self.thumbs.changed.connect(lambda i: self.work.show_model(models.models()[i], i))
        self.hint = self.add(Text("Drag the model on the sheet to turn it."), 16)

    def refresh(self):
        self.thumbs.choose(self.work.model_sample)
        return () if self.work.model else (self.hint,)


class ModelStyle(Part):
    HEAD, NOTHING = "Choose a style", "Turn the model or choose another style."
    LOOKS = ("slices", "relief", "moire")

    def build(self):
        self.looks = self.add(Rows("Drawing style", [look("Slices", "Cut into layers", "slices"), look("Relief", "Lines bent over the shape", "relief"),
                                                     look("Moiré", "Two sets of lines that cross", "moire")]), 7)
        self.looks.changed.connect(lambda i: self.set(look=self.LOOKS[i]))
        self.slider("layers", "Layers", *models.LAYERS, 1, unit(""), 19, 19)
        self.across_name = self.add(Text("Cut across", "label"), 16)
        self.across = self.add(Segments("Cut across", ["X", "Y", "Z"]), 8)
        self.across.changed.connect(lambda i: self.set(axis=i))
        self.through = self.add(Toggle("See-through", "Also draws the lines at the back"), 20)
        self.through.changed.connect(lambda on: self.set(see_through=on))
        self.slider("spacing", "Line spacing", *models.SPACING, .1, unit(" mm", 1), 15, 19)
        self.slider("lift", "Height of the relief", *models.LIFT, 1, unit(" mm"), 19)
        self.pens("pen")
        self.pens("back", "Lines behind", 0)
        self.turns = [self.add(Slider(name, -180, 180, 1, unit("°"), 12), 16, more=True) for name in ("Tilt", "Lean", "Spin")]
        for i, s in enumerate(self.turns):
            s.held.connect(self.work.grip)
            s.changed.connect(lambda v, i=i: self.work.turn_to(v if k == i else old for k, old in enumerate(self.work.turn)))
        self.straight = self.add(Link("Turn it back", "turn_ccw"), 12, True, True)
        self.straight.clicked.connect(lambda: self.work.turn_to(self.work.model.turn))

    def set(self, **new):
        w = self.work
        if new.get("back") == w.settings.rack().one(w.solid.pen):
            new["back"] = -1                                # the same pen as for the others, also when they get another one
        w.set_solid(**new)

    def name(self):
        return self.looks.options[self.looks.at].text()

    def refresh(self):
        w, how = self.work, self.work.solid
        self.looks.choose(self.LOOKS.index(how.look))
        self.across.choose(how.axis)
        self.through.set(how.see_through)
        for key in ("layers", "spacing", "lift"):
            self.bound[key].set(getattr(how, key))
        self.show_pens(pen=how.pen, back=how.pen if how.back < 0 else how.back)
        for s, v in zip(self.turns, w.turn):
            s.set(v)
        self.straight.setEnabled(tuple(w.turn) != tuple(w.model.turn) if w.model else False)
        b = self.bound
        if how.look == "slices":
            return (b["spacing"], b["lift"]) + (() if how.see_through else (b["back"],))
        return b["layers"], self.across_name, self.across, self.through, b["back"]


# ---------- maps

class MapChoice(Part):
    FILES = "Open a route", "Routes (*.gpx *.kml *.kmz *.tcx)"

    def build(self):
        self.open = self.add(Key("Open a route…", icon="open"), 24)
        self.open.clicked.connect(lambda: self.ask(*self.FILES))
        self.drop_too()
        self.add(Text("Samples", "label"), 24)
        self.thumbs = self.add(thumbs(maps.maps()), 8)
        self.thumbs.changed.connect(lambda i: self.work.show_map(maps.maps()[i], i))
        self.words = self.add(Text(), 16)
        self.terrain = self.add(Link("", "picture"), 8, True)
        self.terrain.clicked.connect(self._terrain)

    def _terrain(self):
        if self.work.map and self.work.map.picture:
            self.work.use_terrain(None)
        else:
            self.ask(*PictureChoice.FILES)

    def refresh(self):
        m = self.work.map
        self.thumbs.choose(self.work.map_sample)
        self.words.setText(m.words() if m else "A route comes from a sports watch or from an app for hiking, running or cycling.")
        self.terrain.setText("Leave out the picture" if m and m.picture else "Use a picture for the hills…")
        return ()


class MapStyle(Part):
    HEAD, BACK, NOTHING = "Choose a view", "All views", "This picture has the same brightness everywhere, so there are no hills. Use another one."

    def build(self):
        self.views = self.add(Rows("View", [look("From above", "Lines of the same height", "above"), look("At an angle", "The hills stand up", "tilted")]), 7)
        self.views.changed.connect(lambda i: self.set(tilted=bool(i)))
        self.slider("step", "Height between lines", *maps.STEP, 1, unit(" m"), 11, 19)
        self.slider("lift", "Height of the hills", *maps.LIFT, 1, unit(" mm"), 19)
        self.slider("tilt", "Angle", *maps.TILT, 1, unit("°"), 14)
        self.pens("pen", "Hills")
        self.pens("fifth_pen", "Every 5th line", 0)
        self.pens("route_pen", "Route", 0)
        self.slider("width", "Width of the route", *maps.WIDTH, .05, unit(" mm", 2), 14, more=True)
        self.slider("gap", "Gap beside the route", *maps.GAP, .1, unit(" mm", 1), 15, more=True)

    def set(self, **new):
        self.work.set_terrain(**new)

    def name(self):
        return self.views.options[self.views.at].text()

    def refresh(self):
        w, how, m, b = self.work, self.work.terrain, self.work.map, self.bound
        self.views.choose(int(how.tilted))
        for key in ("lift", "tilt", "width", "gap"):
            b[key].set(getattr(how, key))
        b["step"].set(how.step or w.step or maps.STEP[0])
        self.show_pens(pen=how.pen, fifth_pen=how.fifth_pen, route_pen=how.route_pen)
        if m and m.flat:
            return [self.views, *(p for k, p in b.items() if k not in ("route_pen", "width"))]
        return (() if how.tilted else (b["lift"], b["tilt"])) + (() if m and len(m.route) else (b["route_pen"], b["width"], b["gap"]))


# ---------- shapes

NAMES = {"line": "Line", "circle": "Circle", "square": "Square", "polygon": "Polygon"}


class ShapePart(Part):
    """What both steps show of the chosen shape."""

    def which(self, gap):
        self.pager = self.add(Pager("shape"), gap)
        self.pager.changed.connect(self.work.choose_shape)

    def slider(self, *args, **more):
        s = super().slider(*args, **more)
        s.held.connect(self.work.grip)
        return s

    def set(self, **new):
        self.work.set_shape(**new)

    def show_which(self):
        w, s = self.work, self.work.shape
        n = len(w.shapes)
        self.pager.show_at(w.chosen, n, NAMES[s.kind] + (f", {w.chosen + 1} of {n}" if n > 1 else ""))


class ShapeChoice(ShapePart):
    FILES = PictureChoice.FILES             # there are none of shapes; Ctrl+O still opens something

    def build(self):
        self.add(Text("Add a shape", "label"), 24)
        self.tiles = [Tile(name, kind, f"Add a {name.lower()}") for kind, name in NAMES.items()]
        for kind, t in zip(NAMES, self.tiles):
            t.clicked.connect(lambda _=False, kind=kind: self._add(kind))
        self.add(Row(*self.tiles, gap=8), 8)
        self.which(16)
        self.slider("size", "Size", 2, 420, 1, unit(" mm", 0), 20, 8)
        self.slider("sides", "Sides", *shapes.SIDES, 1, unit(""), 9)
        self.slider("turn", "Turned", *shapes.TURN, 5, unit("°"), 12)
        self.left, self.front = (Number(n, 0, 420, 1, "", 1, True) for n in ("mm from the left", "mm from the front"))
        self.left.changed.connect(lambda v: self._place(0, v))
        self.front.changed.connect(lambda v: self._place(1, v))
        self.places = self.add(Row(*(Titled(n.accessibleName(), n.framed()) for n in (self.left, self.front)), gap=8), 16)
        self.double, self.delete = Key("Duplicate"), Key("Delete")
        self.double.clicked.connect(self._double)
        self.delete.clicked.connect(self.work.drop_shape)
        self.keys = self.add(Row(self.double, self.delete, gap=8), 16)
        self.hint = self.add(Text("Drag a shape on the sheet to move it."), 12)

    def _add(self, kind):
        s = self.work.settings
        self.work.add_shape(shapes.fresh(kind, s.sheet(), s.rack().one(3)))

    def _double(self):
        s, sheet = self.work.shape, self.work.settings.sheet()
        self.work.add_shape(replace(s, x=min(s.x + 4, sheet.w), y=min(s.y + 4, sheet.h)))

    def _bed(self):
        """Where the middle of the chosen shape lies on the bed: from the left and from the front."""
        s, sheet = self.work.shape, self.work.settings.sheet()
        x, y = sheet.to_bed((s.x, s.y))
        return [x, sheet.bed_h - y]

    def _place(self, i, v):
        at, sheet = self._bed(), self.work.settings.sheet()
        at[i] = v
        x, y = sheet.from_bed((at[0], sheet.bed_h - at[1]))
        self.set(x=float(x), y=float(y))

    def refresh(self):
        s, sheet, b = self.work.shape, self.work.settings.sheet(), self.bound
        if not s:
            return self.pager, *b.values(), self.places, self.keys, self.hint
        self.show_which()
        longest = max(sheet.w, sheet.h)
        b["size"].call("Length" if s.kind == "line" else "Size")
        b["size"].range(2, longest, 1, 20)
        for key, slider in b.items():
            slider.set(getattr(s, key))
        for n, v, most in zip((self.left, self.front), self._bed(), (sheet.bed_w, sheet.bed_h)):
            n.range(0, most)
            n.set(v)
        return () if s.kind == "polygon" else (b["sides"],)


class ShapeStyle(ShapePart):
    HEAD, BACK, NOTHING = "Colour and copies", "Back", "The shapes have no colour, or they lie outside the paper."
    PENS = range(4)

    def build(self):
        self.which(8)
        self.pens("pen", gap=12)
        self.slider("width", "Line width", *shapes.WIDTH, .05, unit(" mm", 2), 17)
        self.slider("copies", "Copies", *shapes.COPIES, 1, unit(""), 13)
        self.each = self.add(Text("From one copy to the next", "group"), 24)
        self.slider("dx", "To the right", -84, 84, .5, unit(" mm", plus="+"), 14, 12)
        self.slider("dy", "Up", -84, 84, .5, unit(" mm", plus="+"), 14)
        self.slider("dturn", "Turned", -45, 45, .5, unit("°", plus="+"), 18)
        self.slider("dsize", "Larger", -42, 42, .5, unit(" mm", plus="+"), 14)
        self.add(Text("How much of each pen", "group"), 16, more=True)
        self.mix = [self._share("colour", i, 0, 100, unit(" %"), 10) for i in self.PENS]
        self.slider("dwidth", "Wider with each copy", -1, 1, .05, unit(" mm", plus="+"), 10, 32, more=True)
        self.drifts = self.add(Text("More of each pen with each copy", "group"), 24, more=True)
        self.drift = [self._share("dcolour", i, -20, 20, unit(" %", plus="+"), 8) for i in self.PENS]

    def _share(self, key, i, low, high, show, ticks):
        s = self.add(Slider("", low, high, 1, show, ticks), 16 if i else 12, more=True)
        s.held.connect(self.work.grip)
        s.changed.connect(lambda v: self.set(**{key: tuple(v if k == i else old for k, old in enumerate(getattr(self.work.shape, key)))}))
        return s

    def set(self, **new):
        if "dy" in new:
            new["dy"] = -new["dy"]                          # on the sheet Y goes down
        if "pen" in new:
            new["colour"] = shapes.only(new.pop("pen"))
        super().set(**new)

    def name(self):
        return "More options"

    def refresh(self):
        w, s, b = self.work, self.work.shape, self.bound
        if not s:
            return ()
        self.show_which()
        pens, on = w.settings.rack().pens, w.settings.on
        used = [i for i in self.PENS if s.colour[i]]
        self.show_pens(pen=used[0] if len(used) == 1 else -1)               # with several there is not one to mark
        far = max(w.settings.sheet().w, w.settings.sheet().h)
        for key, part, ticks in (("dx", .2, 14), ("dy", .2, 14), ("dsize", .1, 14)):
            b[key].range(-round(far * part), round(far * part), .5, ticks)
        for key, slider in b.items():
            if key != "pen":
                slider.set(-s.dy if key == "dy" else getattr(s, key))
        for i in self.PENS:
            for slider, values in ((self.mix[i], s.colour), (self.drift[i], s.dcolour)):
                slider.call(pens[i].name)
                slider.set(values[i])
        alone = () if s.copies > 1 else (self.each, b["dx"], b["dy"], b["dturn"], b["dsize"], b["dwidth"], self.drifts, *self.drift)
        return (() if len(w.shapes) > 1 else (self.pager,)) + alone + tuple(m for m, o in zip(self.mix, on) if not o) + tuple(
            m for m, o in zip(self.drift, on) if not o)


IMAGE = {"picture": PictureChoice, "text": TextChoice, "model": ModelChoice, "map": MapChoice, "shapes": ShapeChoice}
STYLE = {"picture": PictureStyle, "text": TextStyle, "model": ModelStyle, "map": MapStyle, "shapes": ShapeStyle}
