"""Line art: finding dark strokes and drawing each one once, along its middle. Small text is traced again on a finer grid."""
import numpy as np

from .lines import Lines, sharp, simplify, walk
from .masks import Blobs, spread, thin
from .pens import brightness


def rounded(x):
    return np.floor(np.asarray(x) + .5)


def otsu(hist):
    """The grey level that best divides a histogram into dark and light."""
    t = np.arange(len(hist))
    dark, light = np.cumsum(hist, dtype=float), hist.sum() - np.cumsum(hist, dtype=float)
    ok = (dark > 0) & (light > 0)
    if not ok.any():
        return 128
    s = np.cumsum(t * hist, dtype=float)
    apart = s / np.maximum(dark, 1) - (s[-1] - s) / np.maximum(light, 1)
    return int(np.where(ok, dark * light * apart * apart, 0).argmax())


def box_mean(v, r):
    """Mean over a square of r pixels each way, smaller at the edges."""
    ny, nx = v.shape
    s = np.zeros((ny + 1, nx + 1), np.int64)
    s[1:, 1:] = v.cumsum(axis=0, dtype=np.int64).cumsum(axis=1)
    y0, y1 = np.maximum(0, np.arange(ny) - r), np.minimum(ny, np.arange(ny) + r + 1)
    x0, x1 = np.maximum(0, np.arange(nx) - r), np.minimum(nx, np.arange(nx) + r + 1)
    up, down = s[y0], s[y1]
    return (down[:, x1] - up[:, x1] - down[:, x0] + up[:, x0]) / ((y1 - y0)[:, None] * (x1 - x0))


def ink_mask(rgb, smooth=0):
    """Which pixels are line: the smaller group, dark on light paper or light on a dark background (a blueprint).

    smooth is for a fine grid, where photo grain is larger than a pixel: average first, and also count anything clearly
    darker than the paper `smooth` pixels around it.
    """
    grey = np.floor(brightness(rgb) * 255 + .5).astype(np.uint8)
    if smooth:
        g = grey.astype(np.uint16)
        r = g[:, :-2] + g[:, 1:-1] + g[:, 2:]
        grey[1:-1, 1:-1] = (r[:-2] + r[1:-1] + r[2:]) // 9
    hist = np.bincount(grey.ravel(), minlength=256)
    t, cut = np.arange(256), otsu(hist)
    inverse = hist[:cut + 1].sum() > grey.size / 2
    paper = t <= cut if inverse else t > cut
    if hist[paper].sum():                                   # move the limit towards the paper, so thin grey lines count too
        cut = int(rounded(cut + ((t * hist)[paper].sum() / hist[paper].sum() - cut) * .6))
    tone = int(hist.argmax())                               # but stay clear of the grain of the paper itself
    side = t <= tone if inverse else t >= tone
    grain = np.sqrt((hist * (t - tone) ** 2)[side].sum() / max(1, hist[side].sum()))
    cut = max(cut, int(rounded(tone + 3.5 * grain))) if inverse else min(cut, int(rounded(tone - 3.5 * grain)))
    out = np.zeros(grey.shape, bool)
    inner = grey[1:-1, 1:-1]
    out[1:-1, 1:-1] = inner >= cut if inverse else inner <= cut
    if smooth:
        around = box_mean(grey, max(3, int(rounded(smooth))))[1:-1, 1:-1]
        out[1:-1, 1:-1] |= (inner - around if inverse else around - inner) > max(3.5 * grain, 14)
    return out


def grown(mask):
    """Strokes made one pixel wider all round, so those of a single pixel are solid enough to thin."""
    out = mask.copy()
    out[2:-2, 2:-2] = spread(mask)[2:-2, 2:-2]
    return out


def blob_lines(blobs, wanted, cw, ch, check):
    """Centre lines (mm) of the wanted groups of pixels, group by group. A dot thins to almost nothing: it becomes a tiny tick."""
    nx = blobs.nx
    px, who = blobs.pixels(wanted)
    if not len(px):
        return []
    size = int(px.max()) + nx + 2
    group = np.zeros(size, np.int32)
    group[px] = who
    left = thin(px, nx, size, check)
    x0, y0, x1, y1 = blobs.boxes()
    out = {k: [] for k in np.flatnonzero(wanted).tolist()}
    for n, w in enumerate(walk(left, nx)):
        if n % 200 == 0:
            check()
        if len(w) >= 3:
            q = left[w]
            k = int(group[q[0]])
            at = np.array([x0[k] - 3, y0[k] - 3])           # measured from the group's own corner, so equal letters come out equal
            s = sharp((np.stack((q % nx, q // nx), axis=1) - at + .5) * (cw, ch), cw)
            if np.hypot(*np.diff(s, axis=0).T).sum() >= 2 * cw:
                out[k].append(s + at * (cw, ch))
    lines = []
    for k, ls in out.items():
        if not ls:
            x, y = (x0[k] + x1[k] + 1) / 2 * cw, (y0[k] + y1[k] + 1) / 2 * ch
            r = max(.15, min(x1[k] - x0[k] + 1, y1[k] - y0[k] + 1) * cw / 4)
            ls = [np.array([[x - r, y], [x + r, y]])]
        lines += ls
    return lines


def line_art(sample, sheet, n, source_width, check=lambda: None):
    """Lines (mm) along the middle of every stroke. source_width: pixels across the picture, which limits how fine text is read."""
    from .styles import grid
    nx, ny, cw, ch = grid(sheet, n)
    mask = grown(ink_mask(sample(nx, ny)))
    check()
    left = thin(np.flatnonzero(mask), nx, mask.size, check)
    lines = []
    for k, w in enumerate(walk(left, nx)):
        if k % 200 == 0:
            check()
        if len(w) >= 3:
            q = left[w]
            s = sharp(np.stack(((q % nx + .5) * cw, (q // nx + .5) * ch), axis=1), cw)
            if np.hypot(*np.diff(s, axis=0).T).sum() >= 1.5:
                lines.append(s)
    found = text_lines(sample, sheet, n, source_width, lines, check)
    if not found or not found[0]:
        return Lines.of(lines)
    text, where, straight = found
    keep = []                                               # leave out the coarse lines where text was found
    for l in lines:
        x = np.minimum(nx - 1, np.floor(l[:, 0] / cw).astype(int))
        y = np.minimum(ny - 1, np.floor(l[:, 1] / ch).astype(int))
        gone = where[y, x]
        if gone.any() and len(straight):
            gone &= ~near_segments(l, straight, .6)
        if not gone.any():
            keep.append(l)
            continue
        cut = np.flatnonzero(np.diff(np.concatenate(([True], gone, [True]))))
        keep += [l[a:b] for a, b in zip(cut[::2], cut[1::2]) if b - a > 1]
    return Lines.of([l for l in keep if np.hypot(*np.diff(l, axis=0).T).sum() >= 1.5] + text)


def near_segments(points, seg, r):
    """Which points lie within r of any of these straight pieces (m, 2, 2)."""
    a, d = seg[:, 0], seg[:, 1] - seg[:, 0]
    v = points[:, None] - a
    t = np.clip((v * d).sum(axis=2) / (d * d).sum(axis=1), 0, 1)
    return (np.hypot(*np.moveaxis(v - t[..., None] * d, 2, 0)) < r).any(axis=1)


def text_lines(sample, sheet, n, source_width, coarse, check):
    """Letter-sized strokes, found and traced on a finer grid.

    Returns (lines, where they are on the coarse grid, the straight pieces of the coarse lines that were real lines), or None.
    """
    from .styles import grid
    gx, gy, gw, gh = grid(sheet, n)
    fine = int(min(3000, n * 4, rounded(source_width * 2)))
    if fine < n * 1.5:
        return None
    nx, ny, cw, ch = grid(sheet, fine)
    mask = ink_mask(sample(nx, ny), 1.5 / cw)
    check()
    band = np.zeros((ny, nx), bool)
    straight = erase_straight(mask, band, coarse, cw, ch, check)
    if straight:                                            # a blob mostly inside an erased band is a sliver of the line, not a letter
        for _ in range(3):
            wide = spread(band, diagonal=False)
            wide[0], wide[-1] = band[0], band[-1]
            band = wide
    blobs = Blobs(mask)
    check()
    x0, y0, x1, y1 = blobs.boxes()
    w, h = x1 - x0 + 1, y1 - y0 + 1
    lo, hi, big = np.minimum(w, h), np.maximum(w, h), max(10 * gw, 12) / cw
    # text-sized: short in one direction (letters, or a whole word where they touch), and not a long thin line
    wanted = (lo < big) & (hi < big * 4) & (hi >= 2) & (blobs.size >= 3) & ~((hi >= big) & (lo * cw < 1.2))
    if straight:
        wanted &= blobs.totals(band) <= blobs.size * .5
    if wanted.sum() > 4000:                                 # not writing but a photo or grain
        return None
    text = blob_lines(blobs, wanted, cw, ch, check)
    if len(text) > 4000:
        return None
    px, _ = blobs.pixels(wanted)
    where = np.zeros((gy, gx), bool)
    where[np.minimum(gy - 1, np.floor((px // nx + .5) * ch / gh).astype(int)), np.minimum(gx - 1, np.floor((px % nx + .5) * cw / gw).astype(int))] = True
    return text, spread(where), np.array(straight).reshape(-1, 2, 2)


def erase_straight(mask, band, coarse, cw, ch, check):
    """Take the long straight lines out of the fine picture: a dimension line that runs into its number would join both into one
    blob. Marks where they were in band and returns them."""
    ny, nx = mask.shape
    steps, out = np.arange(-15, 16), []
    along = np.add.accumulate(np.full(19, .05))
    for k, line in enumerate(coarse):
        if k % 200 == 0:
            check()
        s = simplify(line, .25)
        for a, b in zip(s, s[1:]):
            p, q = a / (cw, ch), b / (cw, ch)
            size = np.hypot(*(q - p))
            if size * cw < 12:
                continue
            ux, uy = (q - p) / size
            c = p + (q - p) * along[:, None]
            # at 19 places along it: from the first ink within 3 pixels, how far the ink reaches to both sides
            off = np.arange(-3, 4)
            x, y = c[:, :1] - uy * off, c[:, 1:] + ux * off
            on = mask[np.clip(rounded(y).astype(int), 0, ny - 1), np.clip(rounded(x).astype(int), 0, nx - 1)]
            first = on.argmax(axis=1)
            row = np.arange(len(along))
            x, y = x[row, first][:, None] - uy * steps, y[row, first][:, None] + ux * steps
            hit = mask[np.clip(rounded(y).astype(int), 0, ny - 1), np.clip(rounded(x).astype(int), 0, nx - 1)]
            wide = 1 + np.logical_and.accumulate(hit[:, 16:], axis=1).sum(axis=1) + np.logical_and.accumulate(hit[:, 14::-1], axis=1).sum(axis=1)
            wide = np.sort(wide[on.any(axis=1)])
            # only a real line: ink nearly all along, of an even, thin width (letters in a row have gaps and change width)
            m = len(wide)
            if m < len(along) * .9 or wide[m >> 1] * cw > 1.5 or wide[int(m * .8)] - wide[int(m * .2)] > 3:
                continue
            out.append((a, b))
            reach = wide[m >> 1] / 2 + 1.6
            r = int(np.ceil(reach))
            dy, dx = np.mgrid[-r:r + 1, -r:r + 1]
            disc = dx * dx + dy * dy <= reach * reach
            t = np.arange(int(np.ceil(size * 2)) + 1) / np.ceil(size * 2)
            at = np.unique(rounded(p + (q - p) * t[:, None]).astype(int), axis=0)
            x, y = (at[:, :1] + dx[disc]).ravel(), (at[:, 1:] + dy[disc]).ravel()
            ok = (x >= 0) & (y >= 0) & (x < nx) & (y < ny)
            mask[y[ok], x[ok]] = False
            band[y[ok], x[ok]] = True
    return out
