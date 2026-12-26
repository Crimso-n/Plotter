"""Turning a picture into pen lines: the colour styles (Contour, Pixel, Circles) and the way into Line art and Notes."""
from dataclasses import dataclass

import numpy as np

from . import ink, masks
from .ink import rounded
from .lines import EMPTY, Lines, edge_smooth, join, order, pixel_lines
from .pens import ANGLE, OFFSET, brightness

AREAS = 8                                   # colours in Contour

# style: lowest, highest and usual detail (cells or pixels across the sheet)
DETAIL = {"contour": (32, 320, 240), "lines": (48, 400, 160), "pixel": (14, 120, 60), "circles": (10, 200, 80),
          "line": (150, 1200, 700), "notes": (800, 3000, 2000)}


class Cancelled(Exception):
    """A newer change is waiting, so this result is not needed any more."""


def go_on():
    """Stands in for check() when nothing can interrupt."""


@dataclass
class Style:
    mode: str = "contour"                   # contour, pixel, circles, line, notes
    detail: int = 240
    colour: bool = True                     # all pens, or only `pen`
    pen: int = 3
    own_outlines: bool = False              # each outline in the pen of its area instead of one pen for all
    edges: bool = True                      # also draw faint edges inside the areas
    ink: float = 1.0
    contrast: float = 1.0
    fit: bool = False
    tidy: bool = True                       # leave the blur along edges out of the areas

    def scale(self):
        """Which DETAIL range applies."""
        return "lines" if self.mode == "contour" and not self.colour else self.mode


def grid(sheet, n):
    """Cells across, cells down, and the size of one cell in mm."""
    cw = sheet.w / n
    ny = max(1, int(rounded(sheet.h / cw)))
    return n, ny, cw, sheet.h / ny


def trace(sample, sheet, rack, style, check=go_on, picture=None):
    """Lines for each of the four pens, in mm on the upright sheet. sample(nx, ny) gives the picture as (ny, nx, 3) colours.

    Line art and Notes also need the picture itself (its size, and any part of it).
    """
    jobs = [EMPTY] * 4
    if style.mode in ("line", "notes"):
        if style.mode == "line":
            lines = ink.line_art(sample, sheet, style.detail, picture.image.width, check)
        else:
            from .notes import notes
            lines = notes(picture.part, picture.image.size, sheet, style.detail, style.contrast, check)
        jobs[rack.one(style.pen)] = order(lines, check=check)
        return jobs
    if style.mode == "contour" and style.colour:
        return colour_contour(sample, sheet, rack, style, check)
    if style.mode == "contour":
        jobs[rack.one(style.pen)] = order(height_lines(sample, sheet, style.detail, check), check=check)
        return jobs
    return cells(sample, sheet, rack, style, check)


# ---------- Pixel and Circles: every cell filled with as much ink as its colour needs

def cells(sample, sheet, rack, style, check):
    nx, ny, cw, ch = grid(sheet, style.detail)
    rgb = sample(nx, ny)
    i, j = np.meshgrid(np.arange(nx), np.arange(ny))
    i[1::2] = i[1::2, ::-1]                                    # there and back, so the pen does not return for every row
    i, j = i.ravel(), j.ravel()
    rgb, centre = rgb[j, i], np.stack(((i + .5) * cw, (j + .5) * ch), axis=1)
    jobs = [EMPTY] * 4
    if style.colour:
        pens, cover = range(4), np.minimum(1, rack.mix_cells(rgb) * style.ink)
    else:
        pens, cover = [rack.one(style.pen)], np.minimum(1, (1 - brightness(rgb)) ** .9 * 1.1)[:, None].repeat(4, axis=1)
    for p in pens:
        if not rack.on[p]:
            continue
        check()
        use = cover[:, p] >= .05
        at, a = centre[use], cover[use, p]
        if style.mode == "pixel":
            jobs[p] = _stamp(at, np.maximum(1, rounded(a * cw / rack.pens[p].width)).astype(int), lambda n: hatch(n, cw, ANGLE[p]))
        else:
            if style.colour:
                at = at + np.array(OFFSET[p]) * cw
            jobs[p] = _stamp(at, a, lambda v: spiral(cw, v, rack.pens[p].width))
    return jobs


def _stamp(at, kind, shape):
    """One line per cell: the shape that belongs to its kind, moved to the middle of the cell."""
    values, back = np.unique(kind, return_inverse=True)
    if not len(values):
        return EMPTY
    shapes = Lines.of([shape(v) for v in values.tolist()])
    out = shapes.pick(back.ravel())
    n = np.diff(out.starts)
    out = Lines(out.points + np.repeat(at, n, axis=0), out.starts)
    return out if (n > 1).all() else out.pick(np.flatnonzero(n > 1))


def hatch(n, size, angle):
    """n lines across a square cell, drawn as one zigzag."""
    t = np.radians(angle)
    dx, dy = np.cos(t), np.sin(t)
    nx, ny, h = -dy, dx, size / 2 * .94
    half = h * (abs(nx) + abs(ny))
    pts = []
    for i in range(n):
        o = -half + (i + .5) * 2 * half / n
        bx, by, t0, t1 = nx * o, ny * o, -1e9, 1e9
        for d, b in ((dx, bx), (dy, by)):
            if abs(d) < 1e-9:
                if abs(b) > h:
                    t1 = -1e9
            else:
                a1, a2 = (-h - b) / d, (h - b) / d
                t0, t1 = max(t0, min(a1, a2)), min(t1, max(a1, a2))
        if t1 - t0 >= .05:
            ends = [(bx + dx * t0, by + dy * t0), (bx + dx * t1, by + dy * t1)]
            pts += ends[::-1] if i % 2 else ends
    return np.array(pts).reshape(-1, 2)


def spiral(size, a, width):
    pitch, r0 = width * .95, max(.3, size * (.14 + .52 * a))
    n = max(1, int(rounded(a ** 1.6 * r0 / pitch)))
    inner = max(.2, r0 - n * pitch)
    steps = n * (8 + int(rounded(r0 * 3)))
    t = np.arange(steps + 1) / steps
    r, turn = r0 + (inner - r0) * t, t * n * 2 * np.pi - np.pi / 2
    return np.stack((r * np.cos(turn), r * np.sin(turn)), axis=1)


# ---------- Contour with one pen: lines of equal brightness, like the height lines on a map

# which sides of a cell (0 top, 1 right, 2 bottom, 3 left) a line crosses, by which corners are brighter (8 4 2 1 = clockwise from top left)
CROSS = [[], [(3, 2)], [(2, 1)], [(3, 1)], [(0, 1)], [(0, 3), (2, 1)], [(0, 2)], [(0, 3)],
         [(0, 3)], [(0, 2)], [(0, 1), (3, 2)], [(0, 1)], [(3, 1)], [(2, 1)], [(3, 2)], []]


def height_lines(sample, sheet, n, check=go_on):
    nx, ny, sx, sy = grid(sheet, n)
    v = brightness(sample(nx + 1, ny + 1)).astype(np.float32).astype(float)
    lo, hi = v.min(), v.max()
    if hi - lo < 1e-6:
        return EMPTY
    tl, tr, bl, br = v[:-1, :-1], v[:-1, 1:], v[1:, :-1], v[1:, 1:]
    j, i = np.mgrid[0:ny, 0:nx]
    out = []
    for k in range(1, 9):
        check()
        lv = lo + (hi - lo) * k / 9
        kind = (tl > lv) * 8 | (tr > lv) * 4 | (br > lv) * 2 | (bl > lv) * 1
        with np.errstate(divide="ignore", invalid="ignore"):
            sides = np.stack((np.stack(((i + (lv - tl) / (tr - tl)) * sx, j * sy), -1), np.stack(((i + 1) * sx, (j + (lv - tr) / (br - tr)) * sy), -1),
                              np.stack(((i + (lv - bl) / (br - bl)) * sx, (j + 1) * sy), -1), np.stack((i * sx, (j + (lv - tl) / (bl - tl)) * sy), -1)), 2)
        pieces, at = [], []
        for c, cross in enumerate(CROSS):
            jj, ii = np.nonzero(kind == c) if cross else ((), ())
            for q, (a, b) in enumerate(cross):
                pieces.append(np.stack((sides[jj, ii, a], sides[jj, ii, b]), 1))
                at.append((jj * nx + ii) * 2 + q)
        pieces, at = np.concatenate(pieces), np.concatenate(at)
        pieces = pieces[np.argsort(at)]
        key = rounded(pieces * 100).astype(np.int64)
        key = key[..., 0] * 100003 + key[..., 1]
        ends = pieces.reshape(-1, 2)
        out += [ends[c] for c in join(key[:, 0], key[:, 1]) if len(c) > 2]
    return Lines.of(out)


# ---------- Contour with all pens: areas of one colour, hatched and outlined

def colour_contour(sample, sheet, rack, style, check):
    nx, ny, cw, ch = grid(sheet, style.detail)
    lab, colours = areas(sample(nx, ny), style.tidy)
    check()
    ink, light = rack.mix_cells(rounded(colours)), brightness(colours)
    jobs, one = [EMPTY] * 4, rack.one(style.pen)

    def add(p, lines, start=None):
        if len(lines):
            jobs[p] = jobs[p] + order(lines, (0, 0) if start is None else start, check)

    for k in range(AREAS):
        for p in range(4):
            a = min(1, ink[k, p] * style.ink)
            if rack.on[p] and a >= .1:
                check()
                add(p, fill(lab == k, sheet, ANGLE[p], rack.pens[p].width, a), jobs[p].points[-1] if len(jobs[p]) else None)
    ends, owner = borders(lab, light)
    drawn = []
    for k in range(AREAS) if style.own_outlines else [None]:
        e = ends if k is None else ends[owner == k]
        if len(e):
            lines = outline(e, nx, cw, ch)
            drawn += lines
            strong = np.where(rack.on, ink[k], -1) if k is not None else None
            add(one if k is None or strong.max() <= 0 else int(strong.argmax()), Lines.of(lines))
    if style.edges:
        faint = edge_lines(sample, sheet, min(900, int(rounded(style.detail * 2.5))), Lines.of(drawn), check)
        p = rack.darkest()
        add(p, faint, jobs[p].points[-1] if len(jobs[p]) else None)
    return jobs


def areas(rgb, tidy=True):
    """Divide a picture into eight colours: which colour each pixel has (ny, nx), and the colours (8, 3)."""
    ny, nx, _ = rgb.shape
    px = rgb.reshape(-1, 3).astype(float)
    n = len(px)
    rank = np.argsort(brightness(px), kind="stable")
    cen = px[rank[((np.arange(AREAS) + .5) * n / AREAS).astype(int)]]
    for _ in range(6):
        lab = np.stack([((px - c) ** 2).sum(axis=1) for c in cen]).argmin(axis=0)
        cnt = np.bincount(lab, minlength=AREAS)
        for c in range(3):
            cen[:, c] = np.where(cnt > 0, np.bincount(lab, px[:, c], AREAS) / np.maximum(cnt, 1), cen[:, c])
    lab = lab.reshape(ny, nx)
    near = _window(lab, 1)                                      # a pixel alone among others takes the commonest colour round it
    own = np.take_along_axis(near, lab[None], 0)[0]
    lab = np.where(own > 1, lab, near.argmax(axis=0))
    return (_tidy(lab, px.reshape(ny, nx, 3), cen) if tidy else lab), cen


def _window(lab, r):
    """How often each colour occurs within r pixels of each pixel: (8, ny, nx)."""
    ny, nx = lab.shape
    c = np.zeros((AREAS, ny + 2 * r + 1, nx + 2 * r + 1), np.int32)
    c[:, r + 1:ny + r + 1, r + 1:nx + r + 1] = lab[None] == np.arange(AREAS)[:, None, None]
    c = c.cumsum(axis=1).cumsum(axis=2)
    w = 2 * r + 1
    return c[:, w:, w:] - c[:, :-w, w:] - c[:, w:, :-w] + c[:, :-w, :-w]


def _tidy(lab, px, cen):
    """Scaling and JPEG blur the edge between two colours, and the in-between colours would become thin areas with an outline on
    both sides. A pixel of a colour that is rare just there, lying between two clear colours with a real jump across it, goes to the
    closer of the two."""
    ny, nx = lab.shape
    alone = _window(lab, 1)
    solid = np.take_along_axis(alone, lab[None], 0)[0] == alone.sum(axis=0)
    total = np.bincount(lab.ravel(), minlength=AREAS)
    clear = np.bincount(lab[solid], minlength=AREAS) >= total * .15        # a colour hardly ever found in a solid patch is no clear colour
    clear &= total > 0
    wide = np.pad(px, ((2, 2), (2, 2), (0, 0)), mode="edge")
    for _ in range(3):
        y, x = np.nonzero(~solid)
        me, c, here = lab[y, x], px[y, x], np.arange(len(y))
        near = _window(lab, 2)[:, y, x]
        own = np.where(clear[me], near[me, here], 0)
        near = near * clear[:, None]
        near[me, here] = 0
        u, v = np.argsort(-near, axis=0, kind="stable")[:2]                 # the two clear colours it has most of around it
        d = cen[v] - cen[u]
        size = np.maximum((d ** 2).sum(axis=1), 1)
        t = ((c - cen[u]) * d).sum(axis=1) / size
        off = np.sqrt(((c - cen[u] - t[:, None] * d) ** 2).sum(axis=1))
        k = np.flatnonzero((near[v, here] > 0) & (own <= near[v, here]) & (size >= 900) & (t >= .02) & (t <= .98) & (off < 30))
        rows, cols = y[k, None] + np.arange(25) // 5, x[k, None] + np.arange(25) % 5
        reach = np.ptp((wide[rows, cols] * d[k, None]).sum(axis=2), axis=1) / size[k]
        k = k[reach > .6]
        if not len(k):
            break
        lab = lab.copy()
        lab[y[k], x[k]] = np.where(t[k] < .5, u[k], v[k])
        alone = _window(lab, 1)
        solid = np.take_along_axis(alone, lab[None], 0)[0] == alone.sum(axis=0)
    return lab


def _steps(first, last, step):
    """first, first + step, ... up to last, added up one by one like the web page does."""
    s = np.full(int((last - first) / step) + 3, step)
    s[0] = first
    s = np.add.accumulate(s)
    return s[s <= last]


def fill(mask, sheet, angle, width, cover):
    """Parallel lines over an area, as far apart as the wanted coverage needs."""
    ny, nx = mask.shape
    cw, ch, a = sheet.w / nx, sheet.h / ny, np.radians(angle)
    dx, dy = np.cos(a), np.sin(a)
    r = np.hypot(sheet.w, sheet.h) / 2 + 2
    o = _steps(-r, r, max(width * .9, min(width * 6, width / cover)))
    t = _steps(-r, r, min(cw, ch) * .5)
    x, y = sheet.w / 2 - dy * o[:, None] + dx * t, sheet.h / 2 + dx * o[:, None] + dy * t
    room = np.zeros((ny + 2, nx + 2), bool)                     # one empty cell all round stands for "off the paper"
    room[1:-1, 1:-1] = mask
    ix = np.clip(np.floor(x / cw) + 1, 0, nx + 1).astype(np.int32)
    iy = np.clip(np.floor(y / ch) + 1, 0, ny + 1).astype(np.int32)
    hit = np.zeros((len(o), len(t) + 2), np.int8)
    hit[:, 1:-1] = room[iy, ix]
    step = np.diff(hit, axis=1)
    row, a0 = np.nonzero(step == 1)
    a1 = np.nonzero(step == -1)[1] - 1
    p = np.stack((x[row, a0], y[row, a0], x[row, a1], y[row, a1]), axis=1)
    p = p[np.hypot(p[:, 2] - p[:, 0], p[:, 3] - p[:, 1]) > .3]
    return Lines(p.reshape(-1, 2), np.arange(0, 2 * len(p) + 1, 2))


def borders(lab, light):
    """The cell edges between two colours: corner numbers (n, 2), and the darker of the two colours."""
    ny, nx = lab.shape
    j, i = np.nonzero(lab[:, 1:] != lab[:, :-1])
    v = np.stack((j * (nx + 1) + i + 1, (j + 1) * (nx + 1) + i + 1), 1)
    a, b, at = lab[j, i], lab[j, i + 1], (j * nx + i) * 2
    j, i = np.nonzero(lab[1:] != lab[:-1])
    h = np.stack(((j + 1) * (nx + 1) + i, (j + 1) * (nx + 1) + i + 1), 1)
    a, b = np.concatenate((a, lab[j, i])), np.concatenate((b, lab[j + 1, i]))
    sort = np.argsort(np.concatenate((at, (j * nx + i) * 2 + 1)))
    return np.concatenate((v, h))[sort], np.where(light[a] <= light[b], a, b)[sort]


def outline(ends, nx, cw, ch):
    """Smooth lines along these cell edges."""
    out, flat = [], ends.ravel()
    for chain in join(ends[:, 0], ends[:, 1]):
        v = flat[chain]
        s = edge_smooth(np.stack((v % (nx + 1), v // (nx + 1)), 1).astype(float), cw, ch)
        if len(s) > 1:
            out.append(s)
    return out


def edge_lines(sample, sheet, n, drawn, check=go_on):
    """Edges too faint for an area of their own, one line each. Those that run along a line already drawn are left out."""
    nx, ny, cw, ch = grid(sheet, n)
    v = brightness(sample(nx, ny)).astype(np.float32).astype(float)
    a, b, c, l, r, e, f, h = v[:-2, :-2], v[:-2, 1:-1], v[:-2, 2:], v[1:-1, :-2], v[1:-1, 2:], v[2:, :-2], v[2:, 1:-1], v[2:, 2:]
    gx, gy = c + 2 * r + h - a - 2 * l - e, e + 2 * f + h - a - 2 * b - c
    m = np.hypot(gx, gy)
    top = m.max() if m.size else 0
    if top < 1e-6:
        return EMPTY
    check()
    size = np.zeros((ny, nx), np.float32)
    size[1:-1, 1:-1] = m
    y, x = np.nonzero(size >= .05 * top)
    at = y * nx + x
    turn = (np.degrees(np.arctan2(gy[y - 1, x - 1], gx[y - 1, x - 1])) + 180) % 180
    step = np.select((turn < 22.5, turn < 67.5, turn < 112.5, turn < 157.5), (1, nx + 1, nx, nx - 1), 1)
    size = size.ravel()
    ridge = (size[at] >= size[at + step]) & (size[at] >= size[at - step])
    at = at[ridge]
    mask = np.zeros(ny * nx, bool)
    mask[at] = True
    strong = np.zeros(ny * nx)
    strong[at] = size[at] >= .12 * top
    blobs = masks.Blobs(mask.reshape(ny, nx))
    px = np.sort(blobs.pixels(blobs.totals(strong) > 0)[0])     # faint edges count where they are joined to a clear one
    lines = Lines.of(pixel_lines(px, nx, cw, ch, 2, check))
    if not len(lines) or not len(drawn):
        return lines
    twice = np.bincount(np.repeat(np.arange(len(lines)), np.diff(lines.starts)), close_to(drawn, .8, lines.points))
    return lines.pick(np.flatnonzero(twice < np.diff(lines.starts) * .6))


def close_to(lines, r, points):
    """Which points are within r of these lines (checked every r / 2 along them)."""
    a, b = lines.points[:-1], lines.points[1:]
    inside = np.ones(len(a), bool)
    inside[lines.starts[1:-1] - 1] = False                      # not from the end of one line to the start of the next
    a, b = a[inside], b[inside]
    n = np.maximum(1, np.ceil(np.hypot(*(b - a).T) / (r / 2))).astype(int)
    k = np.arange((n + 1).sum()) - np.repeat(np.cumsum(n + 1) - (n + 1), n + 1)
    on = np.repeat(a, n + 1, axis=0) + np.repeat(b - a, n + 1, axis=0) * (k / np.repeat(n, n + 1))[:, None]
    wide = 1 << 20

    def cell(p, dx=0, dy=0):
        q = np.floor(p / r).astype(np.int64) + (dx + 1000, dy + 1000)
        return q[:, 1] * wide + q[:, 0]

    key = cell(on)
    sort = np.argsort(key)
    key, on, near = key[sort], on[sort], np.zeros(len(points), bool)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            want = cell(points, dx, dy)
            lo, hi = np.searchsorted(key, want, "left"), np.searchsorted(key, want, "right")
            n = hi - lo
            who = np.repeat(np.arange(len(points)), n)
            j = np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n) + np.repeat(lo, n)
            near[who[np.hypot(*(on[j] - points[who]).T) < r]] = True
    return near
