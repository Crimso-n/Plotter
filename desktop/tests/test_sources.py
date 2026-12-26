"""3D models, maps and shapes: their lines beside the page's, the files they open, and how long they take."""
import io
import time
import zipfile
from dataclasses import asdict, replace

import numpy as np
import pytest
from conftest import fixture, lines, off, pixels

from drawing_robot.core import maps as maps_
from drawing_robot.core.lines import Lines, crop
from drawing_robot.core.maps import Ground, Map, MapError, Terrain, maps, on_ground, open_route, trace_map
from drawing_robot.core.models import Model, ModelError, Solid, models, open_model, picture, trace_model
from drawing_robot.core.parts import close_to, fewer, finer, kept, seen_part, thick
from drawing_robot.core.pens import Rack, default_library
from drawing_robot.core.picture import samples
from drawing_robot.core.program import make_program
from drawing_robot.core.settings import Settings
from drawing_robot.core.shapes import Shape, dashes, fresh, hit, only, starter, trace_shapes
from drawing_robot.core.sheet import Sheet
from drawing_robot.core.styles import Cancelled

CMYK = Rack(default_library())
PAGE_MODELS, PAGE_MAPS, PAGE_SHAPES = fixture("models"), fixture("maps"), {q["name"]: q for q in fixture("shapes")}
CUBE = np.array([(-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1), (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)], float)
SIDES = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]


def cube():
    return np.array([CUBE[[q[0], a, b]] for q in SIDES for a, b in ((q[1], q[2]), (q[2], q[3]))])


def stop():
    raise Cancelled


# ----- 3D models

def model(i):
    r = PAGE_MODELS[i]
    o = r["o"]
    how = Solid({"layers": "slices"}.get(o["sty3"], o["sty3"]), o["L3"], o["AX3"], o["ST3"], o["pB"], o["SP3"], o["AMP3"], o["p3"])
    return trace_model(models()[o["m3"]], tuple(r["turn"]), how, Sheet("A3", r["port"]), CMYK), [Lines.of(lines(j)) for j in r["jobs"]]


@pytest.mark.parametrize("i", [1, 3, 5, 7])
def test_see_through_slices_equal_the_page(i):
    for a, b in zip(*model(i)):
        assert off(a, b) == 0 and off(b, a) < .0005             # the page also has pieces under 1 mm


@pytest.mark.parametrize("i", [8, 9])
def test_reliefs_are_the_pages_without_its_steps(i):
    """The page takes the nearest cell of its grid, so its lines climb in steps of .9 mm."""
    a, b = (q[3] for q in model(i))
    assert len(a) == len(b) and off(a, b, .5) == 0 and off(b, a, .5) == 0 and off(a, b, .2) < .04 and off(b, a, .2) < .04

    def bends(lines):
        return np.concatenate([np.abs(np.diff(np.unwrap(np.arctan2(*np.diff(l, axis=0).T[::-1])))) for l in lines if len(l) > 2])
    assert (bends(b) > .15).mean() > .25 and (bends(a) > .15).mean() < .05


def test_a_relief_is_a_small_file():
    m = models()[0]
    p = make_program(trace_model(m, m.turn, Solid("relief"), Sheet(), CMYK), Settings())
    assert len(p.text()) < 100_000 and len(p.xy) < 15_000


@pytest.mark.parametrize("i", [0, 2, 4, 6])
def test_slices_with_hidden_parts_are_the_pages_without_its_crumbs(i):
    for a, b in zip(*model(i)):
        if len(b):
            assert off(a, b) < .03 and off(b, a) < .03 and abs(a.length() / b.length() - 1) < .03
            assert len(a) < .9 * len(b) and a.lengths().min() >= 1


@pytest.mark.parametrize("i", [10, 11])
def test_moire_draws_its_outline_only_once(i):
    a, b = (q[3] for q in model(i))
    assert off(a, b, .5) < .002 and .75 * b.length() < a.length() < b.length()


def test_a_cube_from_the_front_shows_only_its_front():
    turn, sheet = (-90, 0, 0), Sheet()                      # looking along Y, with Z up
    front = trace_model(Model("Cube", cube()), turn, Solid(layers=10), sheet, CMYK)[3]
    size = .84 * 297
    assert len(front) == 10 and np.allclose(front.lengths(), size, atol=1.5)
    heights = np.sort([l[:, 1].mean() for l in front])
    assert np.allclose(np.diff(heights), size / 10, atol=.01)
    for l in front:
        assert np.ptp(l[:, 1]) < 1e-6 and len(l) <= 4       # no points in the middle of a straight line
    through = trace_model(Model("Cube", cube()), (-60, 0, 30), Solid(layers=10, see_through=True, back=0), sheet, CMYK)
    assert len(through[3]) == 10 and len(through[0]) == 10 and not len(through[1]) and not len(through[2])
    assert through[0].length() == pytest.approx(through[3].length(), rel=.1)


def test_a_pen_that_is_off_is_not_used():
    rack = Rack(default_library(), (True, False, True, False))
    for how in (Solid(back=1, see_through=True), Solid("relief"), Solid("moire")):
        jobs = trace_model(models()[0], (-50, 0, 0), how, Sheet("A5"), rack)
        assert not len(jobs[1]) and not len(jobs[3]) and sum(map(len, jobs)) > 0


def binary_stl(t, head=b"made by a test"):
    kind = np.dtype([("normal", "<f4", 3), ("corners", "<f4", (3, 3)), ("more", "<u2")])
    out = np.zeros(len(t), kind)
    out["corners"] = t
    return head.ljust(80, b" ") + len(t).to_bytes(4, "little") + out.tobytes()


def test_model_files(tmp_path):
    t = cube() * 40 + (300, -20, 7)
    quads = "\n".join("v " + " ".join(map(str, c * 40)) for c in CUBE) + "\nvn 0 0 1\n" + "\n".join("f " + " ".join(f"{i + 1}//1" for i in q) for q in SIDES)
    files = {"binary.stl": binary_stl(t), "tricky.STL": binary_stl(t, b"solid but binary"),
             "written.stl": "solid cube\n" + "".join("facet normal 0 0 0\nouter loop\n" + "".join("vertex %e %e %e\n" % tuple(v) for v in q) + "endloop\nendfacet\n" for q in t)
                            + "endsolid cube\n",
             "quads.obj": quads, "back.obj": quads.replace("f 1//1 4//1 3//1 2//1", "f -8 -5 -6 -7")}
    want = trace_model(Model("", cube()), (-60, 10, 30), Solid(), Sheet(), CMYK)[3]
    for name, data in files.items():
        path = tmp_path / name
        path.write_bytes(data.encode() if isinstance(data, str) else data)
        m = open_model(path)
        assert m.name == name and len(m.triangles) == 12 and np.abs(m.triangles).max() == pytest.approx(1)
        got = trace_model(m, (-60, 10, 30), Solid(), Sheet(), CMYK)[3]
        assert off(got, want) == off(want, got) == 0, name


@pytest.mark.parametrize("name, data, words", [
    ("letter.stl", b"Dear plotter, this is not a model at all. " * 9, "isn’t a model this program can open. Save it as STL or OBJ."),
    ("empty.stl", b"", "isn’t a model this program can open"), ("none.stl", binary_stl(np.zeros((0, 3, 3))), "isn’t a model"),
    ("half.stl", binary_stl(cube())[:-70], "isn’t a model"), ("point.stl", binary_stl(np.ones((5, 3, 3))), "There’s no model in point.stl."),
    ("numbers.stl", binary_stl(np.full((5, 3, 3), np.nan)), "There’s no model in"), ("bad.obj", b"v 0 0 0\nv 1 0 0\nf 1 2 9\n", "isn’t a model"),
    ("words.obj", b"v a b c\nf 1 1 1\n", "isn’t a model")])
def test_files_that_are_no_models(tmp_path, name, data, words):
    (tmp_path / name).write_bytes(data)
    with pytest.raises(ModelError) as e:
        open_model(tmp_path / name)
    assert words in str(e.value) and name in str(e.value)


def test_a_missing_model():
    with pytest.raises(ModelError, match="Can’t find gone.stl. It may have been moved or deleted."):
        open_model("gone.stl")


def test_a_damaged_triangle_is_left_out(tmp_path):
    t = cube()
    t[3] = np.nan
    (tmp_path / "cube.stl").write_bytes(binary_stl(t))
    assert len(open_model(tmp_path / "cube.stl").triangles) == 11


def test_flat_and_tiny_models_do_not_stop_the_program():
    flat = Model("Flat", cube()[2:4] * (1, 1, 0))
    for turn in ((0, 0, 0), (-90, 0, 0), (-55, 0, 0)):
        for look in ("slices", "relief", "moire"):
            for sheet in (Sheet(), Sheet("A6", True)):
                trace_model(flat, turn, Solid(look), sheet, CMYK)
        picture(flat, turn, Sheet())


def test_the_shaded_model_covers_what_its_lines_cover():
    for port in (False, True):
        sheet, m = Sheet("A4", port), models()[2]
        im = np.asarray(picture(m, m.turn, sheet).convert("L")) < 250
        assert im.shape == (sheet.h * 2, sheet.w * 2)
        y, x = np.nonzero(im)
        p = trace_model(m, m.turn, Solid(layers=60, see_through=True), sheet, CMYK)[3].points
        assert np.allclose([x.min() / 2, y.min() / 2, x.max() / 2, y.max() / 2], [*p.min(axis=0), *p.max(axis=0)], atol=2.5)


def big():
    """A bumpy ball of 100 000 triangles."""
    from drawing_robot.core.models import _surface
    r = lambda u, a: 1 + .05 * np.sin(9 * a) * np.sin(14 * u)
    t = _surface(200, 250, lambda u, a: (r(u, a) * np.sin(u * np.pi) * np.cos(a), r(u, a) * np.sin(u * np.pi) * np.sin(a), r(u, a) * np.cos(u * np.pi)))
    assert len(t) == 100_000
    return t


def test_a_large_model_is_quick(tmp_path):
    (tmp_path / "big.stl").write_bytes(binary_stl(big()))
    start = time.perf_counter()
    m = open_model(tmp_path / "big.stl")
    took = [time.perf_counter() - start]
    for work in (lambda: picture(m, m.turn, Sheet(), .8, light=True), lambda: trace_model(m, m.turn, Solid(), Sheet(), CMYK), lambda: trace_model(m, m.turn, Solid("moire"), Sheet(), CMYK)):
        start = time.perf_counter()
        work()
        took.append(time.perf_counter() - start)
    assert took[1] < 1 and max(took) < 3, took               # a tenth of this when the computer has nothing else to do


def test_a_large_model_is_turned_with_fewer_triangles():
    m, sheet = Model("Big", big() / 1.05), Sheet()
    assert 5_000 < len(m.light) < 50_000 and np.abs(m.light).max() <= 1
    a, b = (np.asarray(picture(m, (-50, 0, 20), sheet, 1, light).convert("L")).astype(int) for light in (False, True))
    both = (a < 255) & (b < 255)
    assert both.sum() > .97 * (a < 255).sum() and np.abs(a - b)[both].mean() < 14        # hardly to be told apart
    small = models()[0]
    assert small.light is small.triangles


def test_a_newer_wish_ends_the_older_one():
    for look in ("slices", "relief", "moire"):
        with pytest.raises(Cancelled):
            trace_model(models()[1], (-50, 0, 0), Solid(look), Sheet(), CMYK, stop)
    for tilted in (False, True):
        with pytest.raises(Cancelled):
            trace_map(maps()[0], Terrain(tilted), Sheet(), CMYK, stop)
    with pytest.raises(Cancelled):
        trace_shapes([starter(Sheet())], CMYK, stop)


# ----- maps

class Pixels:
    """A picture that hands out the very pixels the page read."""

    def __init__(self, read):
        self.read = read

    def sampler(self, w, h, contrast):
        def sample(nx, ny):
            assert (nx, ny) == tuple(self.read[:2])
            return pixels(self.read)
        return sample


def inner(ls, sheet, margin=1.6):
    """What lies away from the edge of the paper; there the page stops up to 1.5 mm early."""
    ls = finer(ls, .25)
    return kept(ls, ((ls.points > margin) & (ls.points < (sheet.w - margin, sheet.h - margin))).all(axis=1))


@pytest.mark.parametrize("i", range(len(PAGE_MAPS)), ids=[f"{r['name']} {r['o']['MM']}" for r in PAGE_MAPS])
def test_maps_equal_the_page(i, monkeypatch):
    monkeypatch.setattr(maps_, "soften", lambda h, times: h)        # the page doesn't smooth the steps in a picture
    r, sheet = PAGE_MAPS[i], Sheet()
    o, heights = r["o"], r.get("route") or next(q["route"] for q in PAGE_MAPS if q["name"] == "heights")
    m = maps()[o["msel"]] if o["msel"] < 2 else Map(
        r["name"], on_ground(np.array(heights, float) * ((1, 1, 0) if r["name"] == "flat" else 1)) if r["name"] != "picture" else np.zeros((0, 3)),
        None, Pixels(r["read"]) if r.get("read") else None)
    ground = Ground(m, sheet)
    if r["name"] != "flat":
        assert (ground.low, ground.high, ground.step) == pytest.approx((r["low"], r["high"], o["MST"]), abs=.01)
    how = Terrain(o["MM"] == "3d", o["MST"], o["MHT"], o["MTL"], o["MWT"], o["MGAP"])
    got = trace_map(m, how, sheet, CMYK, ground=ground)
    for pen, (a, b) in enumerate(zip(got, r["jobs"])):
        a, b = inner(crop(a, sheet.w, sheet.h), sheet), inner(Lines.of(lines(b)), sheet)
        if how.tilted and pen == 3:                         # the page draws a line across the drawing in front of its front edge
            b = min(lines(r["jobs"][pen]), key=lambda l: np.ptp(l[:, 1]) - np.ptp(l[:, 0]))
            assert np.ptp(b[:, 0]) == 420
            b = inner(Lines.of([l for l in lines(r["jobs"][pen]) if len(l) != len(b)]), sheet)
        if pen == 3 and len(got[1]):                        # and height lines through the ring at the start and close to the dot at the end
            ends = Lines.of([l for l in got[1] if len(l) < 60])
            a, b = (kept(l, ~close_to(ends, how.gap + 3.2, l.points)) for l in (a, b))
        near = .05 if pen == 3 else .4                      # the page's ring at the start isn't closed, and it keeps the crumbs beside the route
        assert off(a, b, near) < .003 and off(b, a, near) < .012 and len(a) <= len(b), (off(a, b, near), off(b, a, near))


def test_no_line_comes_near_the_route():
    for tilted in (False, True):
        for m in maps():
            how = Terrain(tilted, width=2, gap=3)
            jobs = trace_map(m, how, Sheet(), CMYK)
            assert off(jobs[1], jobs[3], how.gap - .01) == 1 and off(jobs[3], jobs[1], how.gap - .01) == 1
            open_ = [l for l in jobs[3] if np.abs(l[0] - l[-1]).max() > .5]
            assert Lines.of(open_).lengths().min() >= 5     # and it leaves no crumbs


def test_pens_of_a_map():
    how = Terrain(pen=0, fifth_pen=2, route_pen=3)
    jobs = trace_map(maps()[0], how, Sheet(), CMYK)
    assert all(len(jobs[p]) for p in (0, 2, 3)) and not len(jobs[1])
    one = trace_map(maps()[0], how, Sheet(), Rack(default_library(), (False, True, False, False)))
    assert len(one[1]) == sum(map(len, jobs)) and not (len(one[0]) or len(one[2]) or len(one[3]))


GPX = """<?xml version="1.0"?><gpx xmlns="http://www.topografix.com/GPX/1/1" version="1.1"><trk><name>Šmarna gora</name><trkseg>{}</trkseg></trk></gpx>"""
KML = """<?xml version="1.0"?><kml xmlns="http://www.opengis.net/kml/2.2"><Document><Placemark><Point><coordinates>1,2,3</coordinates></Point></Placemark>
<Placemark><LineString><coordinates>\n {} \n</coordinates></LineString></Placemark></Document></kml>"""
TRACK = """<?xml version="1.0"?><kml xmlns="http://www.opengis.net/kml/2.2" xmlns:gx="http://www.google.com/kml/ext/2.2"><gx:Track>{}</gx:Track></kml>"""
TCX = """<?xml version="1.0"?><TrainingCenterDatabase xmlns="http://www.garmin.com/xmlschemas/TrainingCenterDatabase/v2"><Activities><Activity><Lap><Track>{}
<Trackpoint><Time>2026-05-01T10:00:00Z</Time></Trackpoint></Track></Lap></Activity></Activities></TrainingCenterDatabase>"""
WAY = [(14.46 + .02 * np.cos(a), 46.12 + .01 * np.sin(2 * a), 400 + 200 * np.sin(a)) for a in np.linspace(0, 3, 60)]


def route_files():
    kml = KML.format(" ".join("%.8f,%.8f,%.3f" % p for p in WAY))
    kmz = io.BytesIO()
    with zipfile.ZipFile(kmz, "w") as z:
        z.writestr("files/icon.png", b"x")
        z.writestr("doc.kml", kml)
    return {"way.gpx": GPX.format("".join('<trkpt lat="%.8f" lon="%.8f"><ele>%.3f</ele></trkpt>' % (b, a, h) for a, b, h in WAY)),
            "plan.gpx": GPX.replace("trkseg", "rte").format("".join('<rtept lon="%.8f" lat="%.8f"><ele>%.3f</ele></rtept>' % p for p in WAY)),
            "way.kml": kml, "loose.kml": KML.format(" ".join("%.8f, %.8f, %.3f" % p for p in WAY)), "way.kmz": kmz.getvalue(),
            "track.kml": TRACK.format("".join("<gx:coord>%.8f %.8f %.3f</gx:coord>" % p for p in WAY)),
            "way.tcx": TCX.format("".join("<Trackpoint><Position><LatitudeDegrees>%.8f</LatitudeDegrees><LongitudeDegrees>%.8f</LongitudeDegrees></Position>"
                                          "<AltitudeMeters>%.3f</AltitudeMeters></Trackpoint>" % (b, a, h) for a, b, h in WAY))}


@pytest.mark.parametrize("name", route_files())
def test_route_files(tmp_path, name):
    data = route_files()[name]
    (tmp_path / name).write_bytes(data.encode() if isinstance(data, str) else data)
    m = open_route(tmp_path / name)
    assert m.name == name and m.climbs() and m.words() == "The hills are worked out from the heights along your route."
    assert np.allclose(m.route, on_ground(np.array(WAY)), atol=.01)
    east, north = m.route[0, 0] - m.route[-1, 0], m.route[-1, 1] - m.route[15, 1]
    assert east == pytest.approx(.02 * (1 - np.cos(3)) * 111320 * np.cos(np.radians(46.1)), rel=.001) and north > 0
    jobs = trace_map(m, Terrain(step=20), Sheet(), CMYK)
    assert len(jobs[1]) == 3 and len(jobs[3]) > 5


@pytest.mark.parametrize("name, data, words", [
    ("run.fit", b"\x0e\x10\xd9\x07\x00\x00\x00\x00.FIT\x00\x00", "is a FIT file. Export the route as GPX or TCX instead and open that."),
    ("letter.gpx", b"Dear plotter", "isn’t a route this program can open. Use GPX, KML or TCX."), ("empty.gpx", b"", "isn’t a route"),
    ("cut.gpx", route_files()["way.gpx"].encode()[:900], "isn’t a route"), ("page.kmz", b"PK\x03\x04 not really", "isn’t a route"),
    ("web.gpx", b"<html><body>Sign in</body></html>", "There’s no route in web.gpx."), ("one.gpx", GPX.format('<trkpt lat="1" lon="2"/>').encode(), "There’s no route in"),
    ("odd.gpx", GPX.format('<trkpt lat="x" lon="2"/>' * 3).encode(), "isn’t a route"), ("far.gpx", GPX.format('<trkpt lat="9999" lon="2"/>' * 3).encode(), "There’s no route")])
def test_files_that_are_no_routes(tmp_path, name, data, words):
    (tmp_path / name).write_bytes(data)
    with pytest.raises(MapError) as e:
        open_route(tmp_path / name)
    assert words in str(e.value) and name in str(e.value)


def test_a_missing_route():
    with pytest.raises(MapError, match="Can’t find gone.gpx."):
        open_route("gone.gpx")


def test_a_route_without_heights():
    m = Map("flat", on_ground(np.array(WAY) * (1, 1, 0)))
    assert m.words() == "This file has no heights, so only the route is drawn."
    assert "bright is high" in replace(m, picture=samples()[0]).words() and "bright is high" in replace(maps()[0], picture=samples()[0]).words()
    jobs = trace_map(m, Terrain(), Sheet("A4"), CMYK)
    assert len(jobs[1]) == 3 and not len(jobs[3])
    assert m.flat and not any(q.flat for q in maps())
    assert not len(trace_map(m, Terrain(tilted=True), Sheet("A4"), CMYK)[3])        # flat ground is not worth looking at from the side


def test_a_watch_that_stood_still():
    m = Map("still", on_ground(np.array([WAY[0]] * 50)))
    for tilted in (False, True):
        assert np.isfinite(trace_map(m, Terrain(tilted), Sheet("A5", True), CMYK)[1].points).all()


def test_a_long_route_is_quick():
    a = np.linspace(0, 40, 200_000)
    m = Map("long", on_ground(np.stack((14 + .1 * np.cos(a) * np.sin(a / 7), 46 + .1 * np.sin(a), 500 + 300 * np.sin(a / 3)), axis=1)))
    assert len(m.route) <= 3000
    start = time.perf_counter()
    trace_map(m, Terrain(tilted=True), Sheet(), CMYK)
    assert time.perf_counter() - start < 5


# ----- shapes

def shape(d):
    """A shape as the page keeps it."""
    p = d["p"]
    more = (0, 0, 0, (0,) * 4) if p["m"] == "same" else (p["dr"], p["ds"], p["dw"], tuple(p["dc"]))
    return Shape({"ngon": "polygon"}.get(d["t"], d["t"]), d["x"], d["y"], d["s"], d["r"], d["w"], d["sd"], tuple(d["c"]), p["n"], p["dx"], p["dy"], *more)


def test_shapes_equal_the_page():
    r = PAGE_SHAPES["solid"]
    got = trace_shapes([shape(d) for d in r["shapes"]], CMYK)
    for a, b in zip(got, r["jobs"]):
        b = Lines.of(lines(b))
        assert off(a, b) < .003 and off(b, a) == 0          # ours go from one pass to the next without lifting the pen
        assert a.length() == pytest.approx(b.length(), rel=.003) and len(a) <= max(1, .5 * len(b)) or not len(b)


@pytest.mark.parametrize("name", ["start", "mixed"])
def test_mixed_shapes_lie_where_the_page_has_them(name):
    r, sheet = PAGE_SHAPES[name], Sheet()
    got = trace_shapes([shape(d) for d in r["shapes"]], CMYK)
    whole = Lines.of([s.copy(i).points() for s in map(shape, r["shapes"]) for i in range(s.copies)])
    for a, b in zip(got, r["jobs"]):
        b = inner(Lines.of(lines(b)), sheet, 2)
        a = inner(crop(a, sheet.w, sheet.h), sheet, 2)
        assert off(b, a, 5) == 0 and off(a, whole, 1.7) == 0        # the same places, but longer dashes and gaps
        assert len(a) < .7 * len(b) or not len(b)


@pytest.mark.parametrize("share", [.05, .2, .5, .8, .95])
def test_dashes_cover_their_share(share):
    line = Shape("circle", 100, 100, 180).points()
    long = Lines.of([line]).length()
    for pen in (.4, 1):
        d = Lines.of(dashes(line, share, pen, .25))
        assert d.length() + len(d) * pen == pytest.approx(share * long, rel=.08)       # a pen makes each one longer by its own width
        assert off(d, [line], .01) == 0
    square = Shape("square", 100, 100, 90).points()
    corners = np.concatenate(dashes(square, .9, .4, 0))
    assert sum(np.abs(corners - c).max(axis=1).min() < 1e-9 for c in square[:4]) >= 3      # a dash goes round the corner


def test_a_wide_line_is_one_stroke():
    s = Shape("circle", 100, 100, 60, width=3)
    jobs = trace_shapes([s], CMYK)
    assert len(jobs[3]) == 1
    r = np.hypot(*(jobs[3].points - 100).T)
    assert r.min() == pytest.approx(30 - 1.33, abs=.02) and r.max() == pytest.approx(30 + 1.33, abs=.02)
    lines_ = trace_shapes([Shape("line", 100, 100, 60, width=2)], CMYK)[3]
    assert len(lines_) == 1 and lines_.length() == pytest.approx(5 * 60 + 4 * .38)
    assert make_program(jobs, Settings()).strokes == 1


def test_copies_change_step_by_step():
    s = Shape("polygon", 50, 60, 20, 10, .8, 5, (90, 0, 0, 0), 4, 10, 5, 15, -8, .5, (20, 5, 0, 0))
    last = s.copy(3)
    assert (last.x, last.y, last.turn, last.width) == (80, 75, 55, 2.3) and last.size == 1 and last.colour == (100, 15, 0, 0)
    assert s.copy(0) == s


def test_shapes_whose_pens_are_off_use_the_nearest_one():
    rack = Rack(default_library(), (False, True, False, True))
    jobs = trace_shapes([Shape(colour=(100, 0, 0, 0), x=100, y=100)], rack)
    assert [len(j) for j in jobs].count(1) == 1 and not len(jobs[0]) and not len(jobs[2])
    jobs = trace_shapes([Shape(colour=(100, 100, 0, 0), x=100, y=100)], rack)
    assert len(jobs[1]) == 1 and not len(jobs[3])           # one of its two is on
    assert sum(map(len, trace_shapes([Shape(colour=(0, 0, 0, 0))], CMYK))) == 0


def test_the_starter_fits_every_sheet():
    for size in ("A3", "A4", "A5", "A6"):
        for port in (False, True):
            sheet = Sheet(size, port)
            p = make_program(trace_shapes([starter(sheet)], CMYK), replace(Settings(), paper=size, portrait=port))
            assert p.strokes > 5 and p.seconds < 15 * 60
            for kind in ("line", "circle", "square", "polygon"):
                p = trace_shapes([fresh(kind, sheet)], CMYK)[3].points
                assert (p > 0).all() and (p < (sheet.w, sheet.h)).all()


def test_shapes_survive_saving():
    import json
    s = Shape("polygon", 12.5, 60, 20, 10, .8, 5, (90, 0, 5, 0), 4, 10, 5, 15, -8, .5, (20, 5, 0, 0))
    assert Shape.read(json.loads(json.dumps(asdict(s)))) == s
    good = asdict(s)
    for bad in ({}, {**good, "kind": "star"}, {**good, "sides": 2}, {**good, "copies": 1000}, {**good, "x": float("nan")}, {**good, "colour": [1, 2]}, {**good, "size": None}, []):
        with pytest.raises(ValueError):
            Shape.read(bad)
    assert only(2) == (0, 0, 100, 0)


def test_the_shape_under_the_mouse():
    big, small = Shape("square", 100, 100, 80), Shape("circle", 90, 100, 10)
    line = Shape("line", 200, 100, 50, turn=90)
    row = Shape("circle", 250, 50, 10, copies=5, dx=30)
    for shapes in ([big, small, line, row], [small, big, row, line]):
        at = lambda x, y: shapes[n] if (n := hit(shapes, x, y, 3)) >= 0 else None
        assert at(140, 90) is big and at(61.5, 100) is big      # its line, from both sides
        assert at(120, 120) is big                              # inside it, far from any line
        assert at(90, 104) is small and at(90, 100) is small    # the smaller one inside, whichever was added last
        assert at(202, 110) is line and at(208, 100) is None    # a line has no inside
        assert at(370, 50) is row and at(265, 50) is None       # its last copy, and between two of them
        assert at(10, 10) is None
    assert hit([], 5, 5, 3) == -1
    assert hit([small, replace(small)], 90, 100, 3) == 1           # of two equal ones the one on top


def test_shapes_go_along_to_other_paper():
    s = starter(Sheet("A3"))
    small = s.refit(Sheet("A3"), Sheet("A6"))
    assert (small.x, small.y) == pytest.approx((74, 52.5)) and small.size / s.size == pytest.approx(105 / 297) and small.dsize < s.dsize
    assert (small.width, small.dturn, small.copies) == (s.width, s.dturn, s.copies)
    upright = replace(s, x=100).refit(Sheet("A3"), Sheet("A3", True))
    assert (upright.x, upright.y, upright.size) == pytest.approx((100 * 297 / 420, 210, s.size))
    back = small.refit(Sheet("A6"), Sheet("A3"))
    assert (back.x, back.y, back.size, back.dsize) == pytest.approx((s.x, s.y, s.size, s.dsize))


# ----- the tools they share

def test_a_line_along_an_edge_is_not_cut_to_pieces():
    x = np.arange(200) * .5
    line = Lines.of([np.stack((x, 0 * x), axis=1)])
    marks = np.ones(200, bool)
    marks[60:140] = np.arange(80) % 3 > 0                   # to and fro along the edge
    marks[140:] = False
    seen, hidden = seen_part(line, marks, 6)
    assert len(seen) == 1 and len(hidden) == 1 and 60 < seen.points[-1, 0] < 74
    a = np.linspace(0, 2 * np.pi, 201)
    ring = Lines.of([np.stack((np.cos(a), np.sin(a)), axis=1)])
    back = ring.points[:, 1] < -.3                          # its beginning is in the middle of what is seen
    seen, hidden = seen_part(ring, ~back, 3)
    assert len(seen) == 1 and len(hidden) == 1


def test_fewer_points_on_the_same_lines():
    t = np.linspace(0, 2 * np.pi, 400)
    corner = np.array([[0.0, 0], [10, 0], [20, 0], [20, 15], [20, 30]])
    there_and_back = np.array([[0.0, 0], [5, 0], [10, 0], [10, .4], [5, .4], [0, .4]])
    before = Lines.of([np.stack((50 * np.cos(t), 50 * np.sin(t)), axis=1), corner, there_and_back, corner[:2], corner[[0, 0, 0]]])
    after = fewer(before, .01)
    assert len(after) == len(before) and off(before, after, .03) == 0 and off(after, before, .03) == 0
    assert [l.tolist() for l in after][1:3] == [[[0, 0], [20, 0], [20, 30]], [[0, 0], [10, 0], [10, .4], [0, .4]]]
    assert len(after[0]) == 201 and np.array_equal(after[0][[0, -1]], before[0][[0, -1]]) and np.array_equal(after[3], before[3])
    assert len(fewer(Lines.of([]), .01)) == 0


def test_thick_lines_go_there_and_back():
    l = Lines.of([np.array([(0, 0), (10, 0)], float), np.array([(0, 5), (0, 9)], float)])
    t = thick(l, 1.2, .4)
    assert len(t) == 2 and len(t[0]) == 6 and t.length() == pytest.approx(3 * 14 + 2 * 2 * .38)
    assert thick(l, .4, .4) is l
