import json

import numpy as np
import pytest
from conftest import fixture

from drawing_robot.core.lines import Lines, order
from drawing_robot.core.pens import PEN_TYPES, Pen, Rack
from drawing_robot.core.settings import Settings
from drawing_robot.core.shapes import Shape
from drawing_robot.core.sheet import RackPlace, Sheet

B = fixture("basics")


@pytest.mark.parametrize("i", range(3))
def test_mix_gives_the_same_ink_as_the_page(i):
    q = B["mix"][i]
    pens = [Pen(str(k), "", "fine", c, w, s) for k, (c, w, s, _) in enumerate(q["rack"])]
    rack = Rack(pens, [bool(p[3]) for p in q["rack"]])
    got = rack.mix_cells(np.array(B["cols"]))
    assert np.abs(got - np.array(q["out"])).max() < 1e-3


def test_paper_on_the_bed():
    for q in B["bed"]:
        s = Sheet(q["sz"], q["port"], q["turn"])
        assert [s.w, s.h] == q["sheet"]
        assert np.allclose(s.to_bed(np.array([[0, 0], [10, 20], [33.3, 99.9]])), q["out"])


def test_rack_slots():
    r = RackPlace(12, 45)
    assert [r.slot_y(i) for i in range(4)] == [81, 126, 171, 216] == B["slots"]
    assert (r.lane_x, r.slot_x, r.dock_x) == (8, -23, -12) and B["lane"] == 8


def test_pen_types():
    assert PEN_TYPES["marker"].name == "Marker" and (PEN_TYPES["marker"].width, PEN_TYPES["marker"].strength) == (1, .85)
    assert list(PEN_TYPES) == ["fine", "ball", "marker", "pencil", "cpencil", "crayon"]


def test_settings_survive_a_restart(tmp_path):
    f = tmp_path / "settings.json"
    s = Settings()
    s.portrait, s.pen_up, s.port = True, 95, "COM7"
    s.library.append(Pen("x1", "Moder flomaster č", "marker", "#1f35ff", 1.0, .85))
    s.slots[2] = "x1"
    s.shapes = [Shape("circle", 10, 20.5, colour=(0, 50, 0, 100)), Shape("line", copies=3, dturn=5)]
    s.save(f)
    t = Settings.load(f)
    assert t == s and t.rack().pens[2].name == "Moder flomaster č"
    assert not (tmp_path / "settings.damaged.json").exists()


def test_defaults_match_the_machine():
    s = Settings()
    assert (s.pen_up, s.pen_down, s.servo_wait, s.slide, s.swap_speed, s.travel_speed, s.draw_speed, s.acceleration) == (90, 30, 150, -15, 15, 120, 40, 800)
    assert (s.link, s.port, s.y_switch, s.steps_per_mm) == ("usb", "COM5", "front", 80)
    assert [p.name for p in s.rack().pens] == ["Cyan", "Magenta", "Yellow", "Black"]


@pytest.mark.parametrize("text", ["{", "[]", "null", '{"pen_up": "high", "library": 5}', '{"library": [{"id": 1}], "slots": ["zz"]}', '{"on": [false,false,false,false]}', '{"shapes": [{"kind": "star"}]}', ""])
def test_damaged_settings_never_stop_the_program(tmp_path, text):
    f = tmp_path / "settings.json"
    f.write_text(text, encoding="utf8")
    s = Settings.load(f)
    assert s.pen_up == 90 and len(s.library) == 4 and any(s.on) and len(s.rack().pens) == 4
    assert (tmp_path / "settings.damaged.json").read_text(encoding="utf8") == text and s.shapes is None


def test_settings_from_an_older_or_newer_version(tmp_path):
    f = tmp_path / "settings.json"
    f.write_text(json.dumps({"pen_up": 100, "something_new": 5, "spacing": 900}), encoding="utf8")
    s = Settings.load(f)
    assert s.pen_up == 100 and s.spacing == 45       # unknown names are skipped, values out of range fall back
    assert not (tmp_path / "settings.damaged.json").exists()


def test_lines_pack_and_unpack():
    a = [np.array([[0., 0], [1, 2]]), np.array([[3., 4], [5, 6], [7, 8]])]
    q = Lines.of(a)
    assert len(q) == 2 and np.array_equal(q[1], a[1]) and [len(l) for l in q] == [2, 3]
    assert len(Lines.of([])) == 0 and len(q + Lines.of([]) + q) == 4
    assert q.length() == pytest.approx(np.hypot(1, 2) + 2 * np.hypot(2, 2))


def slow_order(ls, start):
    out, c, ls = [], np.array(start, float), [np.array(l) for l in ls]
    while ls:
        best = (1e18, 0, 0)
        for i, l in enumerate(ls):
            for r, p in ((0, l[0]), (1, l[-1])):
                d = np.hypot(*(p - c))
                if d < best[0]:
                    best = (d, i, r)
        l = ls.pop(best[1])
        out.append(l[::-1] if best[2] else l)
        c = out[-1][-1]
    return out


@pytest.mark.parametrize("n,seed", [(1, 1), (2, 2), (60, 3), (150, 4)])
def test_order_always_takes_the_nearest_end(n, seed):
    r = np.random.default_rng(seed)
    ls = [r.uniform(0, [420, 297], (int(r.integers(2, 6)), 2)) for _ in range(n)]
    got = order(Lines.of(ls), (0, 0))
    for a, b in zip(got, slow_order(ls, (0, 0))):
        assert np.array_equal(a, b)


def test_order_is_quick():
    import time
    r = np.random.default_rng(5)
    a = r.uniform(0, [420, 297], (20000, 2))
    ls = Lines(np.stack([a, a + 2], 1).reshape(-1, 2), np.arange(0, 40001, 2))
    t = time.perf_counter()
    order(ls, (0, 0))
    assert time.perf_counter() - t < 1.0
