import time

import numpy as np
import pytest
from conftest import fixture, lines, pixels, recorded_sample, same_lines, same_set

from drawing_robot.core.lines import simplify, smooth
from drawing_robot.core.pens import Rack, brightness, default_library
from drawing_robot.core.picture import samples
from drawing_robot.core.sheet import Sheet
from drawing_robot.core.styles import Cancelled, Style, areas, borders, outline, trace

S = {q["name"]: q for q in fixture("styles")}
CMYK = Rack(default_library())


def run(name, **kw):
    q = S[name]
    o = q["o"]
    style = Style(o["mode"], detail=o["det"], colour=bool(o["col"]), own_outlines=bool(o["oc"]), edges=bool(o["edg"]), ink=o["ink"], contrast=o["con"], pen=o["sp"], fit=o["fit"], **kw)
    return trace(recorded_sample(q["cells"]), Sheet("A3", q["port"]), CMYK, style), [lines(j) for j in q["jobs"]]


@pytest.mark.parametrize("name", ["pixel all", "pixel one", "pixel ink", "circles all", "circles one", "circles portrait"])
def test_cells_equal_the_page(name):
    got, want = run(name)
    for a, b in zip(got, want):
        same_lines(a, b, .002)


@pytest.mark.parametrize("name", ["contour one", "contour one sunset"])
def test_height_lines_equal_the_page(name):
    got, want = run(name)
    for a, b in zip(got, want):
        same_set(a, b, .02)


@pytest.mark.parametrize("name", ["contour all", "contour own colours", "contour edges"])
def test_colour_contour_equals_the_page_without_the_fix(name):
    got, want = run(name, tidy=False)
    for a, b in zip(got, want):
        same_set(a, b, .02)


def trace_sample(i, **kw):
    s = Style(**{"mode": "contour", "detail": 160, **kw})
    sheet = Sheet()
    return trace(samples()[i].sampler(sheet.w, sheet.h, s.fit, s.contrast), sheet, CMYK, s)


def close_pairs(ls, gap=1.0):
    """How much of the outlines (mm) runs along another line less than gap mm away."""
    pts, who = [], []
    for i, l in enumerate(ls):
        for a, b in zip(l, l[1:]):
            n = max(1, int(np.hypot(*(b - a)) / .5))
            pts.append(a + (b - a) * (np.arange(n)[:, None] + .5) / n)
            who += [i] * n
    pts, who = np.concatenate(pts), np.array(who)
    near = 0
    for k in range(0, len(pts), 500):
        d = np.hypot(pts[k:k + 500, None, 0] - pts[None, :, 0], pts[k:k + 500, None, 1] - pts[None, :, 1])
        near += ((d < gap) & (d > .2) & (who[k:k + 500, None] != who[None])).any(axis=1).sum()
    return near * .5


def test_each_border_is_drawn_once():
    """The blur along an edge used to become a thin area of its own, so its border was drawn twice."""
    rgb, sheet, twice = pixels(fixture("poster")["cells"]), Sheet(), []
    for tidy in (False, True):
        lab, colours = areas(rgb, tidy)
        ends, _ = borders(lab, brightness(colours))
        twice.append(close_pairs(outline(ends, 240, sheet.w / 240, sheet.h / 170)))
    assert twice[1] < twice[0] / 5 and twice[1] < 60, twice


def test_the_fix_leaves_thin_lines_and_soft_colours_alone():
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (1200, 850), "#f4e3b5")
    d = ImageDraw.Draw(im)
    d.rectangle((600, 0, 1200, 850), fill="#7f9fb3")
    for y in range(100, 800, 100):
        d.line((50, y, 1150, y + 40), fill="#101010", width=9)          # a line under two cells wide
    rgb = np.asarray(im.resize((240, 170), Image.Resampling.HAMMING))
    (before, _), (after, cen) = areas(rgb, False), areas(rgb, True)
    black = brightness(cen) < .3
    assert black[after].sum() > .9 * black[before].sum() > 1000

    fade = np.zeros((170, 240, 3), np.uint8)                              # colours that run into each other have no blur to remove
    fade[..., 0], fade[..., 1], fade[..., 2] = np.linspace(20, 240, 240), np.linspace(60, 160, 170)[:, None], 90
    assert (areas(fade, False)[0] != areas(fade, True)[0]).mean() < .002


@pytest.mark.parametrize("color", [(255, 255, 255), (0, 0, 0), (90, 140, 60)])
@pytest.mark.parametrize("mode", ["contour", "pixel", "circles"])
@pytest.mark.parametrize("colour", [True, False])
def test_plain_pictures(color, mode, colour):
    s = Style(mode, detail=60, colour=colour, edges=True)
    job = trace(lambda nx, ny: np.full((ny, nx, 3), color, np.uint8), Sheet(), CMYK, s)
    if color == (255, 255, 255):
        assert sum(map(len, job)) == 0
    for part in job:
        assert np.isfinite(part.points).all()


def test_nothing_leaves_the_paper():
    for port in (False, True):
        sheet = Sheet("A5", port)
        for mode, d in (("contour", 90), ("pixel", 40), ("circles", 40)):
            s = Style(mode, detail=d, edges=True)
            for part in trace(samples()[6].sampler(sheet.w, sheet.h), sheet, CMYK, s):
                if len(part):
                    lo, hi = part.points.min(axis=0), part.points.max(axis=0)
                    assert (lo > -2.5).all() and (hi < np.array([sheet.w, sheet.h]) + 2.5).all()


@pytest.mark.parametrize("i,mode,detail,limit", [(3, "contour", 240, 2), (0, "contour", 240, 2.5), (6, "pixel", 60, 1), (7, "circles", 80, 1)])
def test_quick_enough(i, mode, detail, limit):
    t = time.perf_counter()
    trace_sample(i, mode=mode, detail=detail, edges=True)
    assert time.perf_counter() - t < limit


def test_a_newer_change_stops_the_work():
    def stop():
        raise Cancelled
    with pytest.raises(Cancelled):
        trace(samples()[0].sampler(420, 297), Sheet(), CMYK, Style("contour", detail=100), stop)


def test_simplify_and_smooth():
    a = np.array([[0., 0], [1, .01], [2, 0], [3, 5], [4, 0]])
    assert simplify(a, .1).tolist() == [[0, 0], [2, 0], [3, 5], [4, 0]]
    ring = np.array([[np.cos(t), np.sin(t)] for t in np.linspace(0, 2 * np.pi, 41)]) * 10
    ring[-1] = ring[0]
    r = smooth(ring, 2, .3)
    assert np.array_equal(r[0], r[-1]) and 8 < len(r) < 41
