"""Reads G-code the way the plotter does, for the tests. Written on its own, so it shares no mistakes with the program."""
import math
import re


def replay(lines, arc_step=1.0):
    """[(x, y, speed, pen angle, index of the line)] after every move, arcs in steps of 1 mm as Marlin draws them, and the pause times."""
    x = y = None
    f, pen, out, waits, state = 0.0, None, [], 0.0, {}
    for n, line in enumerate(lines):
        c = line.split(";")[0].strip()
        if not c:
            continue
        w = {k: float(v) for k, v in re.findall(r"([A-Z])(-?\d+(?:\.\d+)?)", c)}
        cmd = c.split()[0]
        if cmd == "G28":
            x, y = 0.0 if "X" in c else x, 0.0 if "Y" in c else y
        elif cmd in ("G0", "G1", "G2", "G3"):
            f = w.get("F", f)
            nx, ny = w.get("X", x), w.get("Y", y)
            if cmd in ("G2", "G3"):
                cx, cy = x + w["I"], y + w["J"]
                r, a, b = math.hypot(x - cx, y - cy), math.atan2(y - cy, x - cx), math.atan2(ny - cy, nx - cx)
                sweep = (b - a) % (2 * math.pi) if cmd == "G3" else -((a - b) % (2 * math.pi))
                k = max(1, int(abs(sweep) * r / arc_step), math.ceil(72 * abs(sweep) / (2 * math.pi)))
                for i in range(1, k):
                    out.append((cx + r * math.cos(a + sweep * i / k), cy + r * math.sin(a + sweep * i / k), f / 60, pen, n))
            if (nx, ny) != (x, y):
                out.append((nx, ny, f / 60, pen, n))
            x, y = nx, ny
        elif cmd == "M280":
            if w["S"] >= 0:
                pen = w["S"]
                waits += .3
        elif cmd == "G4":
            waits += w["P"] / 1000
        elif cmd == "M204":
            state["acceleration"] = w["S"]
        else:
            assert cmd in ("G21", "G90", "M400", "M84"), line
    return out, waits, state
