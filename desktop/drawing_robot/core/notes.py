"""Notes: a photo of handwriting. Finds the page, enlarges it to the sheet, takes out printed lines and traces each pen stroke once."""
import numpy as np

from .ink import blob_lines, otsu, rounded
from .lines import EMPTY, Lines
from .masks import Blobs, spread
from .pens import brightness
from .picture import levels


def notes(read, size, sheet, n, contrast=1.0, check=lambda: None):
    """Lines in mm. read(x, y, w, h, nx, ny) gives a part of the picture (in its own pixels) on a grid; size: its width and height."""
    sw, sh = size
    kx, ky = 200, max(2, int(rounded(200 * sh / sw)))
    page = find_page(read(0, 0, sw, sh, kx, ky))
    ys, xs = np.nonzero(page)
    if not len(ys):
        return EMPTY
    x0, y0, w, h = int(xs.min()), int(ys.min()), int(np.ptp(xs)) + 1, int(np.ptp(ys)) + 1
    # the page alone, as big as the sheet allows, on a fine grid
    pw, ph, cw = w * sw / kx, h * sh / ky, sheet.w / n
    scale = min(sheet.w / pw, sheet.h / ph)
    nx, ny = max(8, int(rounded(pw * scale / cw))), max(8, int(rounded(ph * scale / cw)))
    # darkness from the brightest channel: a light blue printed line stays near paper white, dark (or dark blue) ink does not
    light = levels(read(x0 * sw / kx, y0 * sh / ky, pw, ph, nx, ny), contrast).max(axis=2).astype(np.float32)
    inside = page[np.minimum(ky - 1, (y0 + (np.arange(ny) + .5) * h / ny).astype(int))[:, None],
                  np.minimum(kx - 1, (x0 + (np.arange(nx) + .5) * w / nx).astype(int))]
    check()
    dark, faint = strokes(light, inside)
    check()
    t = max(2, int(rounded(nx / 400)))
    both, printed = dark | faint, np.zeros((ny, nx), bool)
    ruled_lines(both, dark, inside, printed, check)
    gap = max(3, int(rounded(nx / 150)))
    long_runs(dark, both, int(rounded(nx * .3)), t, gap, printed)
    long_runs(dark.T, both.T, int(rounded(ny * .3)), t, gap, printed.T)
    check()
    b = Blobs(dark)
    x0, y0, x1, y1 = b.boxes()
    w, h = x1 - x0 + 1, y1 - y0 + 1
    keep = (np.maximum(w, h) >= max(2, int(rounded(nx / 700)))) & (b.size >= 3)                         # specks
    keep &= ~((np.minimum(w, h) > int(rounded(nx / 60))) & (b.size > w * h * .55))                        # binder holes, blots
    keep &= ~((b.totals(printed) > b.size * .7) & ((h <= 2 * t + 2) | (w <= 2 * t + 2)))                  # bits of a printed line
    edge = np.ones((ny, nx), bool)                                                                          # touching the edge of the page
    edge[1:-1, 1:-1] = ~(inside[1:-1, :-2] & inside[1:-1, 2:] & inside[:-2, 1:-1] & inside[2:, 1:-1])
    keep &= b.totals(edge) == 0
    return Lines.of(blob_lines(b, keep, cw, cw, check)).shift((sheet.w - nx * cw) / 2, (sheet.h - ny * cw) / 2)


def find_page(rgb):
    """The biggest bright area of a small copy, with its holes (the writing) filled in and its edge shaved off."""
    grey = np.floor(brightness(rgb) * 255 + .5).astype(int)
    b = Blobs(grey > otsu(np.bincount(grey.ravel(), minlength=256)))
    if not b.count or b.size.max() <= grey.size * .15:
        return np.ones(grey.shape, bool)
    page = np.zeros(grey.size, bool)
    page[b.pixels(np.arange(b.count) == b.size.argmax())[0]] = True
    page = page.reshape(grey.shape)
    out = Blobs(~page, diagonal=False)
    x0, y0, x1, y1 = out.boxes()
    rim = (x0 == 0) | (y0 == 0) | (x1 == grey.shape[1] - 1) | (y1 == grey.shape[0] - 1)
    around = np.zeros(grey.size, bool)
    around[out.pixels(rim)[0]] = True
    around = around.reshape(grey.shape)
    for _ in range(2):
        around = spread(around, diagonal=False)
    return ~around


def strokes(light, inside):
    """What is clearly darker than the paper around it (so shadows do not matter): sure ink, and faint edges of strokes."""
    ny, nx = light.shape
    r = max(4, int(rounded(nx / 80)))

    def total(v):
        s = np.zeros((ny + 1, nx + 1))
        s[1:, 1:] = v.cumsum(axis=0, dtype=float).cumsum(axis=1)
        y0, y1 = np.maximum(0, np.arange(ny) - r), np.minimum(ny, np.arange(ny) + r + 1)
        x0, x1 = np.maximum(0, np.arange(nx) - r), np.minimum(nx, np.arange(nx) + r + 1)
        up, down = s[y0], s[y1]
        return down[:, x1] - up[:, x1] - down[:, x0] + up[:, x0]

    n = total(inside)
    paper = np.where(n > 0, total(light * inside) / np.maximum(n, 1), light).astype(np.float32)
    over = (light.astype(float) - paper)[inside]
    over = over[over > 0]
    grain = np.sqrt((over ** 2).sum() / max(1, len(over)))
    less = paper.astype(float) - light
    dark = inside & (less > np.maximum(4 * grain, .28 * paper))
    faint = inside & ~dark & (less > np.maximum(3 * grain, .14 * paper))
    for _ in range(2):                                      # faint pixels count only next to a dark stroke, not where a printed line touches
        more = faint & spread(dark, diagonal=False)
        more[0], more[-1], more[:, 0], more[:, -1] = False, False, False, False
        dark = dark | more
    return dark, faint


def ruled_lines(both, dark, inside, printed, check):
    """Find the printed lines of ruled paper and take them out of dark, but not where a pen stroke crosses. Marks them in printed."""
    ny, nx = both.shape
    # only thin flat bits can be printed lines; letters have tall strokes
    step = np.diff(np.pad(both.astype(np.int8), ((1, 1), (0, 0))), axis=0).T
    x, a = np.nonzero(step == 1)
    b = np.nonzero(step == -1)[1]
    low = b - a <= 5
    flat = np.zeros((ny + 1, nx), np.int8)
    np.add.at(flat, (a[low], x[low]), 1)
    np.add.at(flat, (b[low], x[low]), -1)
    flat = flat.cumsum(axis=0, dtype=np.int8)[:-1] != 0
    least = max(20, inside[ny >> 1].sum() * .5 * .18)
    margin, done = int(np.ceil(nx * .07)) + 1, []
    room = ny + 2 * margin
    ys, xs = np.nonzero(flat[:, ::2])
    xs = xs * 2
    three = np.zeros((ny + 2, nx), np.int8)                 # flat pixels in a row and its two neighbours
    three[1:-1] = flat
    three[1:-1] += three[:-2] * 0 + np.pad(flat, ((1, 0), (0, 0)))[:-1] + np.pad(flat, ((0, 1), (0, 0)))[1:]
    for band in range(4):                                   # the tilt changes down a photographed page, so find it in four bands
        check()
        here = (ys >= band * ny // 4) & (ys < (band + 1) * ny // 4)
        y, x = ys[here], xs[here]
        best, tilt, rows, a = -1, 0, None, -4.0
        while a <= 4.01:
            q = np.bincount(rounded(y - x * np.tan(np.radians(a))).astype(int) + margin, minlength=room)
            s = float((q.astype(float) ** 2).sum())
            if s > best:
                best, tilt, rows = s, a, q
            a += .2
        slope, p = np.tan(np.radians(tilt)), rows[2:-2]
        top = (p > least) & (p >= rows[1:-3]) & (p >= rows[3:-1]) & (p >= rows[:-4]) & (p >= rows[4:])
        for i in np.flatnonzero(top).tolist():
            r = i + 2 - margin
            if not any(abs(q - r) < 3 and abs(w - tilt) < .5 for q, w in done):
                done.append((r, tilt))
                _erase_ruled(r, slope, flat, three, dark, printed)


def _erase_ruled(r, slope, flat, three, dark, printed):
    """Follow one printed line across the page as it bends, and erase a thin band along it."""
    ny, nx = flat.shape
    seg, x, off = max(20, int(rounded(nx / 40))), np.arange(nx), 0
    begin = np.arange(0, nx, seg)
    straight = r + x * slope
    reach = len(begin) + 2
    bends = np.arange(-reach, reach + 1)
    y = rounded(straight + bends[:, None]).astype(int)
    count = np.add.reduceat(np.where((y >= -1) & (y <= ny), three[np.clip(y + 1, 0, ny + 1), x], 0), begin, axis=1)
    bend = np.empty(nx)
    for k, s in enumerate(begin.tolist()):
        near = count[off + reach - 1:off + reach + 2, k]
        off += int(near.argmax()) - 1
        bend[s:s + seg] = off
    mid = rounded((straight + bend).astype(np.float32).astype(float)).astype(int)

    def at(grid, dy, xs=x, base=mid):
        """Values dy rows from the line, False outside the page."""
        y = base[None] + dy[:, None]
        return np.where((y >= 0) & (y < ny), grid[np.clip(y, 0, ny - 1), xs], False)

    thick = at(flat, np.arange(-4, 5), x[::3], mid[::3]).sum(axis=0)
    thick = np.sort(thick[thick > 0])
    if not len(thick):
        return
    t = max(1, int(np.ceil(thick[len(thick) >> 1] / 2)))
    lo, hi = mid - t, mid + t
    on = np.flatnonzero((lo >= 1) & (hi <= ny - 2))
    rows = mid[on] + np.arange(-t - 1, t + 2)[:, None]
    printed[rows, on] = True
    # a pen stroke that crosses is ink reaching well past the line; there the column is left alone
    above = np.logical_and.accumulate(at(dark, -np.arange(1, 4 * t + 1), on, lo[on])).sum(axis=0)
    below = np.logical_and.accumulate(at(dark, np.arange(1, 4 * t + 1), on, hi[on])).sum(axis=0)
    free = (above <= t) & (below <= t)
    dark[rows[:, free], on[free]] = False


def long_runs(dark, both, shortest, t, gap, printed):
    """Take out long, nearly level runs that are left (the margin line, bent ruled lines). Runs are followed in both, where printed
    lines are unbroken, allowing steps of one pixel and small gaps, and erased from dark except where a pen stroke crosses."""
    ny, nx = both.shape
    room = np.zeros((ny + 2, nx + gap + 2), bool)
    room[1:-1, :nx] = both
    y, x = np.nonzero(both)
    m = len(y)
    if not m:
        return
    number = np.full(room.shape, m, np.int32)
    number[y + 1, x] = np.arange(m)
    after, open_ = np.full(m + 1, m), np.arange(m)          # the next pixel of the run each pixel belongs to
    for g in range(1, gap + 2):
        v, u = y[open_] + 1, x[open_] + g
        nxt = np.where(room[v, u], number[v, u], np.where(room[v - 1, u], number[v - 1, u], number[v + 1, u]))
        after[open_] = nxt
        open_ = open_[nxt == m]
    size, jump = np.ones(m + 1, int), after.copy()          # how many pixels follow, by doubling the step each time
    size[m] = 0
    while (jump != m).any():
        size += size[jump]
        jump = jump[jump]
    seen, follow = bytearray(m + 1), None
    for i in np.flatnonzero((size[:-1] >= shortest) & (y >= 1) & (y <= ny - 2)).tolist():
        if seen[i]:
            continue
        follow = follow or after.tolist()
        run = []
        while i != m:
            run.append(i)
            seen[i] = 1
            i = follow[i]
        v, u = y[run], x[run]
        rows = v + np.arange(-t, t + 1)[:, None]
        ok = (rows >= 0) & (rows < ny)
        printed[rows[ok], np.broadcast_to(u, rows.shape)[ok]] = True
        k = np.arange(1, 3 * t + 1)[:, None]
        up = np.logical_and.accumulate((v - k >= 0) & dark[np.maximum(v - k, 0), u]).sum(axis=0)
        down = np.logical_and.accumulate((v + k < ny) & dark[np.minimum(v + k, ny - 1), u]).sum(axis=0)
        for d in range(-3 * t, 3 * t + 1):
            c = (d >= -up) & (d <= down) & (up + down <= 2 * t)
            dark[v[c] + d, u[c]] = False
