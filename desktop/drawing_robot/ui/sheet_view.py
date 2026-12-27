"""The plotter seen from above, its front at the bottom: paper, rulers, pen rack and pen, all to scale.

It stays in the same place on every step; only what is on the paper changes. Measures without a unit are those of the approved
screens: a box of 888 by 542 with 1.7 of them per millimetre, scaled to the window. Text always stays 13 px.
"""
from dataclasses import dataclass
from time import monotonic, perf_counter

import numpy as np
from PySide6.QtCore import QByteArray, QDataStream, QEvent, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QEventPoint, QFontMetricsF, QImage, QPainter, QPainterPath, QPen, QPixmap, QTransform, qRgb
from PySide6.QtWidgets import QWidget

from ..core.program import DOWN, RACK, UP, Program
from ..core.settings import Settings
from ..core.shapes import hit, shares
from . import theme
from .controls import SLIP, Button
from .theme import box, either, font, painting, write

BOX_W, BOX_H, MM, LEFT, TOP = 888, 542, 1.7, 130, 2
BED_W, BED_H = 420, 297                     # what the frame shows: the largest sheet
LEVELS = (1, 1.5, 2, 3, 4, 6, 8, 12, 16)    # zoom, step by step
PAPER = QColor("#ffffff")
ONPAPER = QColor("#747976")                 # lines on the paper that are not ink: the same in light and dark
WIDE = 3                                    # px; from here a line is drawn with round ends and corners
NEAR = 6                                    # px; so close to a shape's line the mouse takes hold of it
SLOW, REST = .04, 120                       # lines that take longer to paint, s, are only moved until the sheet has been still so long, ms


@dataclass(frozen=True)
class Drawing:
    """A finished drawing and the settings it was made with."""
    program: Program
    settings: Settings


_record = np.dtype([("kind", ">i4"), ("x", ">f8"), ("y", ">f8")])


def _path(points, start):
    """A QPainterPath from many points at once (Qt's own way of storing a path); start: where a new line begins."""
    r = np.empty(len(points), _record)
    r["kind"], r["x"], r["y"] = np.where(start, 0, 1), points[:, 0], points[:, 1]
    data = QByteArray(np.array([len(r)], ">i4").tobytes() + r.tobytes() + np.array([0, 1], ">i4").tobytes())
    path = QPainterPath()
    QDataStream(data) >> path
    return path


class Ink:
    """The lines of a program up to some move, as a picture. Going on only adds lines; any other change starts again.

    For the pen in use it keeps how much of each pixel is covered, because lines closer than a pixel have to add up. The colours of
    different pens are multiplied, as inks on paper are.
    """

    def __init__(self):
        self.key = self.image = self.ways = None
        self.done, self.took = 1, 0                         # took: seconds for painting it from the start

    def upto(self, n, program, pens, scale, size, travel):
        """The first n moves. scale: (x0, sx, y0, sy) from machine mm to pixels of the picture; pens: (colour, width in mm, solidity).
        With travel, `ways` has the moves with the pen up, to be laid over it."""
        key, began = (id(program), tuple(pens), scale, size, travel), perf_counter()
        if again := key != self.key or n < self.done:
            self.key, self.done, self.program = key, 1, program
            self.image = QImage(*size, QImage.Format.Format_RGB32)
            self.image.fill(PAPER)
            self.ways = QImage(*size, QImage.Format.Format_ARGB32_Premultiplied) if travel else None
            if travel:
                self.ways.fill(Qt.GlobalColor.transparent)
            self.slot, self.under, self.cover = -1, None, np.zeros(size[::-1], np.uint8)
            x0, sx, y0, sy = scale
            self.xy = program.xy * [sx, sy] + [x0, y0]
            down = program.kind == DOWN
            self.first, self.last = down & ~np.append(False, down[:-1]), down & ~np.append(down[1:], False)
            self.odd = np.cumsum(self.first) % 2 == 1       # every other stroke
        if n > self.done:
            self._add(np.arange(self.done, n))
            self.done = n
        if again:
            self.took = perf_counter() - began
        return self.image

    def _add(self, i):
        kind, slot = self.program.kind[i], self.program.slot
        if self.ways:
            up, part = self._seen(i[kind == UP], 1)
            if part:
                painter = QPainter(self.ways)
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                painter.setPen(QPen(ONPAPER, .5))
                painter.drawPath(_lines(self.xy[up - 1], self.xy[up]))
                painter.end()
        i = i[kind == DOWN]
        for one in np.split(i, np.flatnonzero(np.diff(slot[i])) + 1):
            if len(one):
                self._ink(one, int(slot[one[0]]))

    def _seen(self, i, reach):
        """The moves that touch the picture, and the part of it they are in: (x0, y0, x1, y1), None if there are none."""
        size = np.array(self.key[3])
        low, high = np.minimum(self.xy[i - 1], self.xy[i]) - reach, np.maximum(self.xy[i - 1], self.xy[i]) + reach
        seen = (high > 0).all(1) & (low < size).all(1)
        if not seen.any():
            return i[:0], None
        a, b = np.maximum(np.floor(low[seen].min(0)), 0), np.minimum(np.ceil(high[seen].max(0)), size)
        return i[seen], [int(v) for v in (*a, *b)]

    def _ink(self, i, slot):
        """These moves, all of one pen."""
        colour, wide, solid = self.key[1][slot]
        wide *= abs(self.key[2][1])
        if slot != self.slot:                               # another pen: what is there stays under its lines
            self.slot, self.under = slot, self.image.copy()
            self.cover[:] = 0
            full = [255 - v for v in tint(colour, solid)]
            self.table = [qRgb(*(round(255 - v * n / 255) for v in full)) for n in range(256)]
        i, part = self._seen(i, wide / 2 + 2)
        if not part:
            return
        x0, y0, x1, y1 = part
        w, h = x1 - x0, y1 - y0
        cover = self.cover[y0:y1, x0:x1]
        for half in (i[self.odd[i]], i[~self.odd[i]]):      # lines beside each other are drawn apart, so their edges add up too
            if len(half):
                cover += np.minimum(self._covered(half, wide, x0, y0, w, h), 255 - cover)
        now = np.ascontiguousarray(cover)
        layer = QImage(now.data, w, h, w, QImage.Format.Format_Indexed8)
        layer.setColorTable(self.table)
        painter = QPainter(self.image)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        painter.drawImage(x0, y0, self.under, x0, y0, w, h)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Multiply)
        painter.drawImage(x0, y0, layer)
        painter.end()

    def _covered(self, i, wide, x0, y0, w, h):
        """How much of each pixel these moves cover, 0 to 255. Thin lines are drawn larger and scaled down, because Qt lets lines under
        a pixel wide swallow each other."""
        f = min(4, max(1, int(np.ceil(1.2 / wide))))
        im = QImage(w * f, h * f, QImage.Format.Format_RGB32)
        im.fill(0xff000000)
        painter = QPainter(im)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(Qt.GlobalColor.white, wide * f, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap)
        a, b = self.xy[i - 1], self.xy[i]
        d = b - a
        long = np.hypot(d[:, 0], d[:, 1])
        if wide < WIDE or len(i) > 5000 or np.minimum(long, w + h).sum() > 50000:       # separate lines are much faster than whole strokes
            painter.setPen(pen)
            d *= wide * .39 / np.maximum(long, 1e-9)[:, None]                           # as much ink as the round end of the pen leaves
            a, b = a - d * self.first[i][:, None], b + d * self.last[i][:, None]
            painter.drawPath(_lines((a - [x0, y0]) * f, (b - [x0, y0]) * f))
        else:
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            for k in range(0, len(i), 50):
                part = i[k:k + 50]
                new = np.concatenate(([True], np.diff(part) > 1))
                at = np.arange(len(part)) + np.cumsum(new)
                points, start = np.empty((len(part) + int(new.sum()), 2)), np.zeros(len(part) + int(new.sum()), bool)
                points[at], points[at[new] - 1], start[at[new] - 1] = self.xy[part], self.xy[part[new] - 1], True
                painter.drawPath(_path((points - [x0, y0]) * f, start))
        painter.end()
        if f > 1:
            im = im.scaled(w, h, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        return np.frombuffer(im.constBits(), np.uint8).reshape(h, im.bytesPerLine() // 4, 4)[:, :w, 0].copy()


def _lines(a, b):
    """Separate lines from the points a to the points b."""
    points = np.empty((2 * len(a), 2))
    points[0::2], points[1::2] = a, b
    return _path(points, np.tile([True, False], len(a)))


def tint(colour, solid):
    """The colour that white paper has where this ink covers it; on anything else it is multiplied with what is there."""
    return [255 - solid * (255 - v) for v in QColor(colour).getRgb()[:3]]


def blend(colour, rack):
    """The colour that white paper has where so much of each pen's ink lies on it."""
    rgb = [255.0] * 3
    for share, pen in zip(shares(colour, rack), rack.pens):
        rgb = [v * (1 - share / 100 * (1 - c / 255)) for v, c in zip(rgb, tint(pen.color, pen.alpha()))]
    return QColor(*(round(v) for v in rgb))


def looks(rack):
    """How each pen's line looks: (colour, width in mm, solidity)."""
    return [(p.color, p.width, p.alpha()) for p in rack.pens]


class Slot(Button):
    """A pen in the rack, drawn by the sheet; here it can be clicked, reached with Tab and read aloud."""

    def paintEvent(self, _):
        pass


class SheetView(QWidget):
    slot_clicked = Signal(int)
    zoomed = Signal(float)
    picked = Signal(int)                    # the mouse went down on this shape
    moved = Signal(float, float)            # its middle is to be here now, in mm on the upright sheet
    turned = Signal(float, float)           # the model was dragged so far, in mm on the upright sheet
    held = Signal(bool)                     # the shape or the model is being dragged, or was let go
    asked = Signal()                        # the empty sheet was tapped

    def __init__(self):
        super().__init__()
        self.setAccessibleName("The plotter from above: paper, rulers and pen rack")
        self.settings, self.drawing, self.picture = Settings(), None, None
        self.fit = False                    # the picture is shown whole, with white around it
        self.time = None                    # seconds into the program; None: everything is drawn
        self.travel = False
        self.chosen = -1                    # the slot whose panel is open
        self.shapes, self.ring, self.turns = [], -1, False  # what can be dragged: shapes (the one with a ring is chosen), or a model
        self.drop = "", ""                  # words shown while there is nothing to draw: large ones, and small ones under them
        self.drag = False                   # a file is being held over the window
        self.zoom, self.pan = 1.0, (0.0, 0.0)               # pan: what is in the back left corner of the frame, in mm
        self.names = True                   # the pens' names beside the rack; a phone has no room for them
        self.box = QRectF(0, 0, BOX_W, BOX_H)
        self._ink, self._still, self._photo, self._others, self._held = Ink(), (None, None), (None, None), (None, None), None
        self._whole = None, 0, None, None   # the last picture of the whole sheet: its key, how far it goes, itself, and the moves with the pen up
        self.rough = False                  # the sheet is moving: the picture of the lines that is there moves along
        self._rest = QTimer(self, singleShot=True, interval=REST)
        self._rest.timeout.connect(self._sharpen)
        self._mouse = QPointF(-1, -1)
        self._grip, self._from, self._moved = None, None, False             # what the mouse holds, since where, whether it has moved
        self._finger, self._slip, self._pinch, self._tap = None, None, None, (0.0, QPointF())
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_AcceptTouchEvents, theme.touch)
        self.slots = [Slot("") for _ in range(4)]
        for i, s in enumerate(self.slots):
            s.setParent(self)
            s.clicked.connect(lambda _=False, i=i: self.slot_clicked.emit(i))
            s.setCursor(Qt.CursorShape.PointingHandCursor)
        self._name_slots()

    # ----- what to show

    def show_settings(self, settings):
        self.settings = settings
        self._name_slots()
        self._place_slots()
        self.update()

    def show_picture(self, picture, fit):
        self.picture, self.fit, self.drawing, self.time = picture, fit, None, None
        self.update()

    def show_drawing(self, drawing, time=None):
        if drawing is not self.drawing:
            self._whole = None, 0, None, None
        self.drawing, self.time = drawing, time
        self.update()

    def hold(self, shapes, ring=-1, turns=False):
        """What can be dragged. The shapes are painted as long as there is no drawing of them."""
        if (shapes, ring, turns) != (self.shapes, self.ring, self.turns):
            self.shapes, self.ring, self.turns = shapes, ring, turns
            self._point(self._mouse)
            self.update()

    def show_time(self, seconds):
        if seconds != self.time:
            self.time = seconds
            self.update()

    def pen_at(self):
        """(x, y, slot) of the pen in machine coordinates while a drawing is played or plotted; slot -1: it holds none."""
        if self.drawing is None or self.time is None:
            return None
        x, y, slot, *_ = self.drawing.program.position(self.time)
        return x, y, slot

    def set_slots_open(self, on):
        for s in self.slots:
            s.setEnabled(on)

    # ----- where things are

    def set_frame(self, x, y, w):
        """Only the bed, its rulers and the rack, on a narrow screen: the bed this wide, with its corner here."""
        k = w / BED_W / MM
        self.set_box(x - LEFT * k, y - TOP * k, BOX_W * k, False)

    def set_box(self, x, y, w, names=True):
        box, self.box, self.names = self.box, QRectF(x, y, w, w * BOX_H / BOX_W), names
        self._place_slots()
        if box != self.box:
            self._stir()

    @property
    def k(self):
        return self.box.width() / BOX_W

    @property
    def frame(self):
        """The part of the window that shows the bed, on whole pixels so its edges are sharp."""
        k = self.k
        a, b = round(self.box.x() + LEFT * k), round(self.box.y() + TOP * k)
        return QRectF(a, b, round(BED_W * MM * k), round(BED_H * MM * k))

    def scale(self, settings=None, still=False):
        """(x0, sx, y0, sy): from machine mm to this window. still: without zoom, as for the rack."""
        f, s = self.frame, settings or self.settings
        z, (px, py) = (1, (0, 0)) if still else (self.zoom, self.pan)
        m = f.width() / BED_W * z
        if s.y_switch == "front":                           # machine Y counts from the front edge
            return f.x() - px * m, m, f.y() + (BED_H - py) * m, -m
        return f.x() - px * m, m, f.y() - py * m, m

    def paper(self, settings=None):
        """The sheet, in window pixels."""
        x0, m, y0, sy = self.scale(settings)
        sheet = (settings or self.settings).sheet()
        return QRectF(QPointF(x0, min(y0, y0 + sheet.bed_h * sy)), QPointF(x0 + sheet.bed_w * m, max(y0, y0 + sheet.bed_h * sy)))

    def _on_sheet(self, at):
        """A place in the window, in mm on the upright sheet."""
        paper, sheet = self.paper(), self.settings.sheet()
        m = paper.width() / sheet.bed_w
        return sheet.from_bed(((at.x() - paper.x()) / m, (at.y() - paper.y()) / m))

    def _upright(self, p):
        """Lets a painter work in mm on the upright sheet; portrait paper lies on its side."""
        paper, sheet = self.paper(), self.settings.sheet()
        p.translate(paper.topLeft())
        p.scale(paper.width() / sheet.bed_w, paper.width() / sheet.bed_w)
        if sheet.portrait:
            p.setTransform(QTransform(0, 1, -1, 0, sheet.h, 0) if sheet.turn == "cw" else QTransform(0, -1, 1, 0, 0, sheet.w), True)

    def _place_slots(self):
        x0, m, y0, sy = self.scale(still=True)
        rack = self.settings.place()
        for i, s in enumerate(self.slots):
            left, right = (self.box.x() - 28, x0 + (rack.slot_x + 10) * m) if self.names else (0, x0)
            s.setFixedSize(round(right - left), max(24, round((40 if self.names else self.settings.spacing * MM) * self.k)))
            s.move(round(left), round(y0 + rack.slot_y(i) * sy - s.height() / 2))

    def _name_slots(self):
        now = self._held if self._held is not None else -1
        for i, (s, pen) in enumerate(zip(self.slots, self.settings.rack().pens)):
            s.setAccessibleName(f"Slot {i + 1}, {pen.name}" + (", drawing now" if i == now else "" if self.settings.on[i] else ", switched off"))
            s.setToolTip(f"Slot {i + 1}: {pen.name}. Click to change it.")

    # ----- zoom

    def zoom_to(self, zoom, at=None):
        """at: the point of the window that stays where it is."""
        zoom, f = min(16.0, max(1.0, zoom)), self.frame
        at = at or f.center()
        m = f.width() / BED_W
        x, y = self.pan[0] + (at.x() - f.x()) / m / self.zoom, self.pan[1] + (at.y() - f.y()) / m / self.zoom
        self._pan_to(zoom, x - (at.x() - f.x()) / m / zoom, y - (at.y() - f.y()) / m / zoom)

    def _pan_to(self, zoom, x, y):
        pan = min(max(0.0, x), BED_W * (1 - 1 / zoom)), min(max(0.0, y), BED_H * (1 - 1 / zoom))
        if (zoom, pan) != (self.zoom, self.pan):
            changed, self.zoom, self.pan = zoom != self.zoom, zoom, pan
            self._point(self._mouse)
            self._stir()
            if changed:
                self.zoomed.emit(zoom)

    def _stir(self):
        """The sheet moves or gets another size. If painting the lines takes long, they are painted when it rests."""
        if self.drawing and self._ink.took > SLOW:
            self.rough = True
            self._rest.start()
        self.update()

    def _sharpen(self):
        self.rough = False
        self.update()

    def zoom_step(self, way):
        near = [z for z in LEVELS if (z > self.zoom + .01 if way > 0 else z < self.zoom - .01)]
        if near:
            self.zoom_to(near[0] if way > 0 else near[-1])

    def wheelEvent(self, e):
        if self.frame.contains(e.position()) and e.angleDelta().y():
            self.zoom_to(self.zoom * 2 ** (e.angleDelta().y() / 360), e.position())
        e.accept()

    # ----- dragging

    def _under(self, at):
        """What the mouse would take hold of here: the number of a shape, "turn", "pan" or None."""
        if not self.frame.contains(at):
            return None
        if self.shapes:
            n = hit(self.shapes, *self._on_sheet(at), either(NEAR, 16) * self.settings.sheet().bed_w / self.paper().width())
            if n >= 0:
                return n
        return "pan" if self.zoom > 1 else "turn" if self.turns and self.paper().contains(at) else None

    def _point(self, at):
        """The mouse is here: its cursor shows what it can do."""
        self._mouse = at
        what, C = self._under(at) if self._grip is None else self._grip, Qt.CursorShape
        shape = C.ArrowCursor if what is None else C.SizeAllCursor if isinstance(what, int) else C.OpenHandCursor if self._grip is None else C.ClosedHandCursor
        if self.cursor().shape() != shape:
            self.setCursor(shape)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._take(e.position())

    def _take(self, at):
        self._grip, self._from, self._moved = self._under(at), (at, self.pan), False
        if isinstance(self._grip, int):
            s = self.shapes[self._grip]
            self._from = self._on_sheet(at) - (s.x, s.y)                # from its middle to the mouse
            self.picked.emit(self._grip)
        self._point(at)

    def mouseMoveEvent(self, e):
        self._pull(e.position())

    def _pull(self, at):
        if self._grip == "pan":
            (a, (x, y)), m = self._from, self.frame.width() / BED_W * self.zoom
            self._pan_to(self.zoom, x - (at.x() - a.x()) / m, y - (at.y() - a.y()) / m)
        elif self._grip is not None:
            if not self._moved:
                self._moved = True
                self.held.emit(True)
            if self._grip == "turn":
                far, self._from = self._on_sheet(at) - self._on_sheet(self._from[0]), (at, self.pan)
                self.turned.emit(*far)
            else:
                self.moved.emit(*np.round(self._on_sheet(at) - self._from))
        else:
            self._point(at)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.let_go()
            self._point(e.position())

    def leaveEvent(self, _):
        self._mouse = QPointF(-1, -1)

    def let_go(self):
        if self._moved:
            self.held.emit(False)
        self._grip, self._moved = None, False

    def mouseDoubleClickEvent(self, e):
        self._closer(e.position())

    def _closer(self, at):
        if self.frame.contains(at):
            self.zoom_to(1 if self.zoom > 1 else 3, at)

    # ----- fingers

    def event(self, e):
        T = QEvent.Type
        if e.type() == T.TouchBegin and self.childAt(e.points()[0].position().toPoint()):
            e.ignore()                                      # a slot; Qt makes a click of it
            return False
        if e.type() in (T.TouchBegin, T.TouchUpdate, T.TouchEnd, T.TouchCancel):
            self._touch(e.type() == T.TouchBegin, [p.position() for p in e.points() if p.state() != QEventPoint.State.Released], e.type() == T.TouchCancel)
            return True
        return super().event(e)

    def _touch(self, begins, at, never=False):
        """One finger does what a mouse would, two enlarge and move the sheet. at: where they are now."""
        if begins:
            self._finger, self._slip, self._pinch = at[0], None, None
            self._take(at[0])
        if len(at) > 1:
            f, m = self.frame, self.frame.width() / BED_W
            middle, far = (at[0] + at[1]) / 2, max(1.0, QPointF.dotProduct(at[0] - at[1], at[0] - at[1]) ** .5)
            if not self._pinch:                             # what is between the fingers stays between them
                self.let_go()
                self._finger, self._pinch = None, (self.zoom / far, self.pan[0] + (middle.x() - f.x()) / m / self.zoom, self.pan[1] + (middle.y() - f.y()) / m / self.zoom)
            each, x, y = self._pinch
            zoom = min(16.0, max(1.0, each * far))
            self._pan_to(zoom, x - (middle.x() - f.x()) / m / zoom, y - (middle.y() - f.y()) / m / zoom)
        elif at:
            if self._pinch:                                 # one of the two is up: the other one goes on moving the sheet
                self._pinch, self._slip = None, QPointF()
                self._grip, self._from = "pan" if self.zoom > 1 else None, (at[0], self.pan)
            if self._slip is None and (at[0] - self._finger).manhattanLength() > SLIP:
                self._slip = at[0] - self._finger           # from here on it is no tap; nothing jumps
            if self._slip is not None:
                self._pull(at[0] - self._slip)
        else:
            tap = self._finger if self._slip is None and not never else None
            self.let_go()
            if tap is not None:
                (when, where), self._tap = self._tap, (monotonic(), tap)
                if self._tap[0] - when < .35 and (tap - where).manhattanLength() < 4 * SLIP:
                    self._tap = 0.0, tap
                    self._closer(tap)
                elif self.frame.contains(tap) and not (self.drawing or self.picture or self.shapes):
                    self.asked.emit()
            self._finger = None

    # ----- painting

    def paintEvent(self, _):
        pen = self.pen_at()
        if (held := pen[2] if pen else None) != self._held:
            self._held = held
            self._name_slots()
        with painting(self) as p:
            p.drawPixmap(0, 0, self._background())
            self._marks(p, pen)
            f = self.frame
            p.setClipRect(f)
            self._sheet(p, f)
            p.setClipping(False)
            box(p, f.x() - 1, f.y() - 1, f.width() + 2, f.height() + 2, None, 0, theme.now.rule)
            if pen:
                self._pen(p, pen, f)

    def _background(self):
        """Rulers and rack; they change rarely, so they are kept as a picture."""
        s, held, d = self.settings, -1 if self._held is None else self._held, self.devicePixelRatioF()
        key = (theme.now.name, self.size(), self.box, self.names, d, self.zoom, self.pan, held, self.chosen, s.dock, s.spacing, s.slide, s.y_switch,
               tuple(s.on), tuple((p.name, p.color) for p in s.rack().pens))
        if key != self._still[0]:
            picture = QPixmap(self.size() * d)
            picture.setDevicePixelRatio(d)
            picture.fill(theme.now.ground)
            p = QPainter(picture)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            self._rulers(p)
            self._rack(p, held)
            p.end()
            self._still = key, picture
        return self._still[1]

    def _rulers(self, p):
        t, f, k = theme.now, self.frame, self.k
        x0, m, y0, sy = self.scale()
        step = 100 if self.zoom < 2 else 50 if self.zoom < 4 else 20 if self.zoom < 8 else 10 if self.zoom < 14 else 5
        size = lambda n: (10 if n % 10 == 0 else 6 if n % 5 == 0 else 4) * k
        fine = step / 10
        first, last = int(np.ceil((f.x() - x0) / m / fine - .01)), int((f.right() - x0) / m / fine + .01)
        words = [n for n in range(first, last + 1) if n % 10 == 0]
        for n in range(first, last + 1):
            p.fillRect(QRectF(round(x0 + n * fine * m), f.bottom() + 6 * k, 1, size(n)), t.edge)
        for n in words:
            x, text = x0 + n * fine * m, f"{n * step // 10}" + (" mm" if n == words[-1] else "")
            wide = 80
            at = x if x < f.x() + 4 else x - wide / 2
            write(p, text, at, f.bottom() + max(26 * k, 19) - 9, wide, 18, t.muted, 13, 400, "left" if x < f.x() + 4 else "centre", True)
        ends = sorted(((f.y() - y0) / sy, (f.bottom() - y0) / sy))
        first, last = int(np.ceil(ends[0] / fine - .01)), int(ends[1] / fine + .01)
        for n in range(first, last + 1):
            y = y0 + n * fine * sy
            p.fillRect(QRectF(f.right() + 6 * k, round(y) - (1 if y >= f.bottom() - 1 else 0), size(n), 1), t.edge)
            if n % 10 == 0:
                write(p, f"{n * step // 10}", f.right() + max(20 * k, 10), y - 9, 40, 18, t.muted, 13, 400, "left", True)

    def _marks(self, p, pen):
        """Blue marks on the rulers where the pen is."""
        if pen:
            f, k, (x0, m, y0, sy) = self.frame, self.k, self.scale(self.drawing.settings)
            x, y = x0 + pen[0] * m, y0 + pen[1] * sy
            if f.x() - 1 <= x <= f.right() + 1:
                p.fillRect(QRectF(x - 1.5, f.bottom() + 3 * k, 3, 14 * k), theme.now.blue)
            if f.y() - 1 <= y <= f.bottom() + 1:
                p.fillRect(QRectF(f.right() + 3 * k, y - 1.5, 14 * k, 3), theme.now.blue)

    def _rack(self, p, held):
        t, k, s, (x0, m, y0, sy) = theme.now, self.k, self.settings, self.scale(still=True)
        rack, pens = s.place(), s.rack().pens
        x, ys = x0 + rack.slot_x * m, [y0 + rack.slot_y(i) * sy for i in range(4)]
        top, end = min(ys) - 39.5 * m, max(ys) + 39.5 * m
        right = x + 10 * m
        box(p, x - 11 * m, top, 21 * m, end - top, t.surface, 5 * k, t.rule)
        for i, y in enumerate(ys):
            way = QPainterPath(QPointF(x, y))               # the slot: along the rack, then out to the paper
            way.lineTo(x, y + s.slide * sy)
            way.lineTo(right, y + s.slide * sy)
            p.setPen(QPen(t.recess, 11 * m, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap, Qt.PenJoinStyle.RoundJoin))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(way)
            round_dot(p, x, y, 10.2 * k, t.recess)
            if self.names:
                write(p, str(i + 1), x - 20, y - max(13 * m, 10 * k + 10) - 9, 40, 18, t.muted, 13, 500, "centre")
            else:                                           # the slots are too close for a number between them
                write(p, str(i + 1), x - 11 * m - 24, y - 9, 20, 18, t.ink if s.on[i] else t.muted, 13, 500, "right")
            if i == held:
                pass                                        # its place is empty while it draws
            elif not s.on[i]:
                round_dot(p, x, y, 9 * k, None, t.edge, 1.5)
            else:
                round_dot(p, x, y, 10 * k, t.pen, t.pen_edge, 1)
                round_dot(p, x, y, 6.5 * k, QColor(pens[i].color))
            if i == self.chosen:
                round_dot(p, x, y, 13 * k, None, t.blue, 3)
            if not self.names:
                continue
            wide, end_x = 60 * k + 28, self.box.x() + 60 * k
            weight = 600 if i == held else 500
            write(p, pens[i].name, end_x - wide, y - 9, wide, 18, t.ink if s.on[i] else t.muted, 13, weight, "right")
            if i == held:
                line = min(wide, p.fontMetrics().horizontalAdvance(pens[i].name))
                p.fillRect(QRectF(end_x - line, y + 9, line, 3), t.blue)

    def _sheet(self, p, f):
        d = self.drawing
        paper = self.paper(d.settings if d else None)
        p.fillRect(paper, PAPER)
        if d:
            self._drawn(p, d, paper.intersected(f))
        elif self.picture:
            self._picture(p, paper)
        elif self.shapes:
            self._shapes(p, paper.intersected(f))
        elif self.drop[0]:
            self._empty(p, paper)
        if 0 <= self.ring < len(self.shapes):
            self._around(p, self.shapes[self.ring], paper)
        if self.drag:
            self._empty(p, paper, True)
        t = theme.now
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(t.rule, 1))
        p.drawRect(paper.adjusted(-.5, -.5, .5, .5))

    def _pixels(self, part):
        """The pixels of the screen that a part of the window touches, whatever Windows' scaling is: their corner, and (width, height)."""
        r = self.devicePixelRatioF()
        a = QPointF(np.floor(part.x() * r), np.floor(part.y() * r))
        return a, (int(np.ceil(part.right() * r) - a.x()), int(np.ceil(part.bottom() * r) - a.y()))

    def _drawn(self, p, d, part):
        """The ink on the part of the paper that is in the frame."""
        if part.isEmpty():
            return
        r, g = self.devicePixelRatioF(), d.program
        a, size = self._pixels(part)
        x0, m, y0, sy = self.scale(d.settings)
        scale = x0 * r - a.x(), m * r, y0 * r - a.y(), sy * r
        pens = looks(d.settings.rack())
        x, y, slot, kind, i, _ = g.position(self.time) if self.time is not None else (0, 0, 0, RACK, len(g.xy), 0)
        ink = self._ink
        now = lambda: (ink.key, ink.done, ink.image, ink.ways)
        fits = lambda key, done, *_: key and (*key[:2], key[4]) == (id(g), tuple(pens), self.travel) and done <= i
        if self.rough and fits(*now()):
            there = [one for one in (self._whole, now()) if fits(*one)]                 # the whole sheet under it, for what was outside until now
        else:
            ink.upto(i, g, pens, scale, size, self.travel)
            there = [now()]
            if self.zoom == 1:
                self._whole = now()
        p.save()
        p.scale(1 / r, 1 / r)                               # pixel for pixel
        p.translate(a)
        for key, _, *layers in there:
            x1, m1, y1, _ = key[2]                          # where it was painted for; it is there still unless the sheet is moving
            more = scale[1] / m1
            to = scale[0] - x1 * more, scale[2] - y1 * more
            p.save()
            if more == 1:
                p.translate(*(round(v) for v in to))
            else:
                p.translate(*to)
                p.scale(more, more)
                p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            for image in filter(None, layers):
                p.drawImage(0, 0, image)
            p.restore()
        p.restore()
        if kind == DOWN or (kind == UP and self.travel):    # the move it is in the middle of
            if kind == DOWN:
                colour, wide, solid = pens[slot]
                c, wide = QColor(*(round(v) for v in tint(colour, solid))), wide * m
                p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Multiply)
            else:
                c, wide = QColor(ONPAPER), .5
            c.setAlphaF(min(1, max(.4, wide)))
            p.setPen(QPen(c, max(1, wide), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(x0 + g.xy[i - 1][0] * m, y0 + g.xy[i - 1][1] * sy), QPointF(x0 + x * m, y0 + y * sy))
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)

    def _picture(self, p, paper):
        """The picture as it will lie on the paper; portrait paper lies on its side."""
        sheet, r = self.settings.sheet(), self.devicePixelRatioF()
        m = paper.width() / sheet.bed_w
        size = round(sheet.w * m / self.zoom * r), round(sheet.h * m / self.zoom * r)
        key = self.picture, self.fit, size if self.zoom == 1 else None, sheet
        if key != self._photo[0]:
            im, part = self.picture.on_paper(sheet.w, sheet.h, self.fit)
            from PIL import Image
            if self.zoom == 1 and part[2] - part[0] > size[0]:
                im = im.resize(size, Image.Resampling.HAMMING, box=part)
            elif part != (0, 0, *im.size):
                im = im.crop([round(v) for v in part])
            data = im.tobytes()
            self._photo = key, QPixmap.fromImage(QImage(data, *im.size, 3 * im.width, QImage.Format.Format_RGB888).copy())
        p.save()
        self._upright(p)
        p.drawPixmap(QRectF(0, 0, sheet.w, sheet.h), self._photo[1], QRectF(self._photo[1].rect()))
        p.restore()

    def _shapes(self, p, part):
        """The shapes themselves. All but the chosen one are kept as a picture, so that it can be moved smoothly."""
        if part.isEmpty():
            return
        r, rack, (a, size) = self.devicePixelRatioF(), self.settings.rack(), self._pixels(part)
        key = (tuple(s for n, s in enumerate(self.shapes) if n != self.ring), a, size, r, self.zoom, self.pan, self.settings.sheet(),
               rack.on, tuple((pen.color, pen.alpha()) for pen in rack.pens))
        if key != self._others[0]:
            image = QImage(*size, QImage.Format.Format_RGB32)
            image.fill(PAPER)
            self._lay(image, a, key[0])
            self._others = key, image
        image = self._others[1].copy()
        self._lay(image, a, [s for n, s in enumerate(self.shapes) if n == self.ring])
        p.save()
        p.scale(1 / r, 1 / r)                               # pixel for pixel
        p.drawImage(a, image)
        p.restore()

    def _lay(self, image, a, shapes):
        """Paints shapes on a picture that begins at the pixel a: lines as wide as they will be, in the colours their pens make together."""
        rack, r, multiply = self.settings.rack(), self.devicePixelRatioF(), QPainter.CompositionMode.CompositionMode_Multiply
        for shape in shapes:
            alike = not any(shape.dcolour)                  # copies in one colour cover each other, as ink from one pen does; it is quicker too
            layer = QImage(image.size(), QImage.Format.Format_ARGB32_Premultiplied) if alike else image
            if alike:
                layer.fill(Qt.GlobalColor.transparent)
            p = QPainter(layer)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            if not alike:
                p.setCompositionMode(multiply)
            p.translate(-a)
            p.scale(r, r)
            self._upright(p)
            for i in range(shape.copies):
                s = shape.copy(i)
                points = s.points()
                p.setPen(QPen(blend(s.colour, rack), s.width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
                p.drawPath(_path(points, np.arange(len(points)) == 0))
            p.end()
            if alike:
                p = QPainter(image)
                p.setCompositionMode(multiply)
                p.drawImage(0, 0, layer)
                p.end()

    def _around(self, p, shape, paper):
        """A ring around the chosen shape and a dot in its middle."""
        sheet, blue = self.settings.sheet(), theme.THEMES["light"].blue
        m, (x, y) = paper.width() / sheet.bed_w, sheet.to_bed((shape.x, shape.y))
        x, y = paper.x() + x * m, paper.y() + y * m
        r, line = (shape.reach() + shape.width / 2) * m + 6, QPen(blue, 1.5)
        line.setDashPattern([4, 3])
        line.setCapStyle(Qt.PenCapStyle.FlatCap)
        p.setPen(line)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(x, y), r, r)
        round_dot(p, x, y, 3.5, blue)

    def _empty(self, p, paper, held=False):
        """The dashed frame that says a file can be dropped here."""
        m = 14 * MM * self.k
        pen = QPen(theme.THEMES["light"].blue if held else ONPAPER, 3 if held else 1.5)
        pen.setDashPattern([v / pen.widthF() for v in (7, 6)])
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        p.setPen(pen)
        p.setBrush(QColor(255, 255, 255, 225) if held else Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(paper.adjusted(m, m, -m, -m), 4, 4)
        t, room = theme.THEMES["light"], paper.adjusted(m + 8, m, -m - 8, -m)
        large, small = ("Drop it to open it", "") if held else self.drop
        texts, flags = [(large, font(20, 600), t.ink), (small, font(15, 400), t.muted)], Qt.AlignmentFlag.AlignHCenter | Qt.TextFlag.TextWordWrap
        high = [QFontMetricsF(f).boundingRect(QRectF(0, 0, room.width(), 999), flags, text).height() if text else 0 for text, f, _ in texts]
        if sum(high) > room.height():
            texts, high = texts[:1], high[:1]
        y = room.center().y() - sum(high) / 2
        for (text, f, colour), h in zip(texts, high):
            p.setFont(f)
            p.setPen(colour)
            p.drawText(QRectF(room.x(), y, room.width(), h), flags, text)
            y += h

    def _pen(self, p, pen, f):
        x0, m, y0, sy = self.scale(self.drawing.settings)
        x, y, k = x0 + pen[0] * m, y0 + pen[1] * sy, self.k
        if self.zoom > 1 and not f.contains(QPointF(x, y)):
            return
        colour = QColor(self.drawing.settings.rack().pens[pen[2]].color) if pen[2] >= 0 else PAPER
        round_dot(p, x, y, max(8, 11 * k), theme.THEMES["light"].pen, PAPER, 2)
        round_dot(p, x, y, max(4.5, 6.5 * k), colour)


def round_dot(p, x, y, r, fill, line=None, width=1):
    p.setPen(QPen(line, width) if line else Qt.PenStyle.NoPen)
    p.setBrush(fill if fill else Qt.BrushStyle.NoBrush)
    p.drawEllipse(QPointF(x, y), r, r)
