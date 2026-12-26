import time

import numpy as np
import pytest
from conftest import bits, fixture, lines, pixels, recorded_sample, same_drawing

from drawing_robot.core import ink, masks
from drawing_robot.core.lines import Lines
from drawing_robot.core.notes import notes
from drawing_robot.core.pens import Rack, default_library
from drawing_robot.core.picture import samples
from drawing_robot.core.sheet import Sheet
from drawing_robot.core.styles import Cancelled, Style, trace

I = fixture("ink")
CMYK = Rack(default_library())


def test_ink_mask_equals_the_page():
    rgb = pixels(I["mask"]["cells"][0])
    assert np.array_equal(ink.ink_mask(rgb), bits(I["mask"]["out"], 200))
    assert np.array_equal(ink.ink_mask(rgb, 4), bits(I["smooth"], 200))


@pytest.mark.parametrize("name,grow", [("thin", True), ("thin1", False)])
def test_thinning_equals_the_page(name, grow):
    m = bits(I["mask"]["out"], 200) != 0
    m = ink.grown(m) if grow else m
    out = np.zeros(m.size, np.uint8)
    out[masks.thin(np.flatnonzero(m), 200, m.size)] = 1
    assert np.array_equal(out.reshape(m.shape), bits(I["mask"][name], 200))


def test_thinning_a_large_dark_area_is_quick():
    m = np.zeros((1500, 2000), bool)
    m[100:1400, 100:1900] = True
    t = time.perf_counter()
    left = masks.thin(np.flatnonzero(m), 2000, m.size)
    assert 0 < len(left) < 5000 and time.perf_counter() - t < 2.5


def test_groups_of_pixels():
    r = np.random.default_rng(1)
    for density in (.2, .45, .6):
        m = r.random((40, 60)) < density
        for diagonal in (True, False):
            b = masks.Blobs(m, diagonal)
            seen, want = np.zeros(m.shape, int), []
            for y, x in zip(*np.nonzero(m)):
                if seen[y, x]:
                    continue
                todo, n = [(y, x)], len(want) + 1
                seen[y, x], size = n, 0
                while todo:
                    v, u = todo.pop()
                    size += 1
                    for dv in (-1, 0, 1):
                        for du in (-1, 0, 1):
                            q = v + dv, u + du
                            if (diagonal or not (dv and du)) and 0 <= q[0] < 40 and 0 <= q[1] < 60 and m[q] and not seen[q]:
                                seen[q] = n
                                todo.append(q)
                want.append(size)
            assert b.count == len(want) and b.size.tolist() == want
            px, who = b.pixels(np.ones(b.count, bool))
            assert np.array_equal(seen.ravel()[px], who + 1)
            x0, y0, x1, y1 = b.boxes()
            k = b.count // 2
            y, x = np.nonzero(seen == k + 1)
            assert (x0[k], y0[k], x1[k], y1[k]) == (x.min(), y.min(), x.max(), y.max())


def test_line_art_equals_the_page():
    got = ink.line_art(recorded_sample(I["line"]["cells"]), Sheet(), 300, I["sw"])
    same_drawing(got, lines(I["line"]["out"]))


def test_notes_equal_the_page():
    q = fixture("notes")
    reads = iter(q["reads"])

    def read(x, y, w, h, nx, ny):
        c = next(reads)
        assert (nx, ny) == (c[0], c[1])
        return pixels(c)
    got = notes(read, q["size"], Sheet(), q["n"])
    same_drawing(got, lines(q["out"]))


@pytest.mark.parametrize("i,mode,limit", [(4, "line", 2.0), (5, "notes", 4.0), (0, "line", 4.0), (0, "notes", 4.0)])
def test_quick_enough(i, mode, limit):
    p, sheet = samples()[i], Sheet()
    t = time.perf_counter()
    s = Style(mode, detail={"line": 700, "notes": 2000}[mode])
    job = trace(p.sampler(sheet.w, sheet.h), sheet, CMYK, s, picture=p)
    assert time.perf_counter() - t < limit
    assert not any(len(j) for j in job[:3])
    if (i, mode) == (0, "notes"):                         # no page and no writing in this one
        return
    assert len(job[3]) > 0
    lo, hi = job[3].points.min(axis=0), job[3].points.max(axis=0)
    assert (lo >= -.5).all() and (hi <= np.array([sheet.w, sheet.h]) + .5).all()


@pytest.mark.parametrize("color", [255, 0, 120])
@pytest.mark.parametrize("mode", ["line", "notes"])
def test_plain_pictures(color, mode):
    from PIL import Image

    from drawing_robot.core.picture import Picture
    p, sheet = Picture("p", Image.new("RGB", (600, 400), (color,) * 3)), Sheet()
    job = trace(p.sampler(420, 297), sheet, CMYK, Style(mode, detail={"line": 300, "notes": 800}[mode]), picture=p)
    assert isinstance(job[3], Lines) and len(job[3]) < 5


def test_can_be_stopped():
    p, n = samples()[4], [0]

    def stop():
        n[0] += 1
        if n[0] > 5:
            raise Cancelled
    with pytest.raises(Cancelled):
        trace(p.sampler(420, 297), Sheet(), CMYK, Style("line", detail=700), stop, p)
