# Drawing Robot for Windows Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One `Drawing Robot.exe`, written in Python, that does everything the web page does, in the new look, and plots over COM5.

**Architecture:** `core` turns pictures, text, models, maps and shapes into lines in millimetres and lines into G-code, with no
window code in it. `link` sends G-code over USB or Wi-Fi from a worker thread. `ui` is a PySide6 window with its own painted controls.

**Tech Stack:** Python 3.12, PySide6-Essentials 6.8.3, numpy 1.26.4, Pillow, pyserial 3.5, PyInstaller, pytest; Node + Playwright to
record what the page does; Wine to run the `.exe`.

**Spec:** `docs/superpowers/specs/2026-12-26-python-app-design.md`

## Global Constraints
- Versions exactly as above. `core` and `link` never import PySide6.
- Bed X −29…427, Y −6…303. Pen `M280 P0 S<angle>` between `M400` and `G4 P<wait>`, then `M280 P0 S-1`. Pen swaps change Y only at
  the lane X 8 or along a slot's L. 80 steps/mm. 115200 baud.
- Defaults as on the page: pen up 90, down 30, wait 150 ms, slide −15, swap 15 mm/s, travel 120, draw 40, acceleration 800,
  spacing 45, rack 12 mm from the sheet. Connection USB, port COM5.
- Spacing 4, 8, 12, 16, 24, 32. Text 28, 20, 15, 13 px. Saira only. Colours from the Scriber tokens.
- Main button 44 px plus a 3 px key, other controls 36 px, nothing you click smaller than 24 px.
- Sentence case. Messages say what happened and what to do next.
- The public repo gets no names, addresses or private links.

## Review Focus
1. A phone photo that is turned by EXIF, see-through, CMYK or 48 megapixels: opens upright, on white, without freezing. (Task 2)
2. A white or one-colour picture: "Nothing to draw", no crash. (Task 3)
3. The cable is pulled, the board resets, or the port is busy: a plain message, the pen state is known, Send works again. (Task 7)
4. File names, folders and text with č š ž, and letters the pen fonts lack: open, save and write without an error. (Tasks 5, 10)
5. A damaged or older settings file: the program starts with defaults and keeps the damaged file aside. (Task 1)

## Files
```
desktop/requirements.txt, README.md, build_exe.sh, drawing_robot.spec, run.py
desktop/drawing_robot/core/  settings.py pens.py sheet.py picture.py lines.py styles.py ink.py notes.py hand.py docx.py
                             shapes.py models.py maps.py plan.py gcode.py
desktop/drawing_robot/link/  usb.py wifi.py awake.py
desktop/drawing_robot/ui/    theme.py controls.py sheet_view.py worker.py window.py steps.py dialogs.py
desktop/drawing_robot/assets/ fonts, hand fonts, samples, icon
desktop/tests/  record.js (page → fixtures), fixtures/, test_*.py
```

## Shared types
- A line is an `(n, 2)` float array in mm on the upright paper, Y down. A job is `list` of 4 lists of lines, one per rack slot.
- `sample(nx, ny) -> uint8 (ny, nx, 3)` gives the picture on a grid with contrast applied. Tests pass recorded pixels instead.
- Long work takes `check()`, which raises `Cancelled` when a newer change is waiting.

---

### Task 1: Settings, pens, sheet
**Files:** `core/settings.py`, `core/pens.py`, `core/sheet.py`, `tests/record.js`, `tests/test_basics.py`

**Produces:** `Settings` (dataclass, `load(path)`, `save(path)`), `Pen(id, name, type, color, width, strength)`, `PEN_TYPES`,
`Rack(library, slots, on)` with `active()`, `Rack.mix(rgb (k,3)) -> (k,4)`, `Sheet(size, portrait, turn)` with `w, h, bed_w, bed_h,
to_bed(points)`, `RackPlace(dock, pitch)` with `lane_x, slot_x, slot_y(i)`.

- [ ] `record.js` opens a copy of the page with hooks, records the pixels each style reads and the lines it makes, and writes
  `tests/fixtures/*.json.gz` (small grids, under 1.5 MB together).
- [ ] Tests: `mix` equals the page for 200 colours and three racks (±0.001); `to_bed` equals the page for all sizes and turns;
  slots at Y 81, 126, 171, 216; settings survive a round trip; a damaged file gives defaults and leaves `settings.damaged.json`.
- [ ] Implement, run `pytest desktop/tests/test_basics.py`, commit.

### Task 2: Opening pictures
**Files:** `core/picture.py`, `tests/test_picture.py`, `assets/samples/*.png` (the eight samples, drawn by the page)

**Produces:** `Picture(name, image, style)`, `open_picture(path)`, `Picture.sampler(w, h, fit, contrast) -> sample`, `levels(rgb, contrast)`,
`box(x, y, w, h, nx, ny)` for Notes, `samples()`.

- [ ] Tests: `levels` equals the page exactly; a turned EXIF photo is upright; see-through becomes white; CMYK, 16-bit grey, GIF and
  a 48-megapixel photo open; a text file raises `PictureError` with a plain message; Fill crops, Fit keeps all.
- [ ] Implement, test, commit.

### Task 3: Lines and the colour styles
**Files:** `core/lines.py`, `core/styles.py`, `tests/test_styles.py`

**Produces:** `simplify, smooth, sharp, edge_smooth, order, chain, walk_pixels`; `Style(mode, detail, colour, outlines, edges, ink,
contrast, pen, fit)`; `trace(sample, sheet, rack, style, check) -> job`; `grid(sheet, n)`.

- [ ] Tests against the page's lines from the same pixels: Pixel and Circles (all pens, one pen), Contour one pen, Contour all pens
  with the double-outline fix off. Lines, order and points agree within 0.02 mm.
- [ ] Test the fix: on the Poster no border is drawn twice within 1 mm, and the total outline length drops.
- [ ] White, black and one-colour pictures give an empty or plain job without an error. Contour at 240 on A3 takes under 2 s.
- [ ] Implement with numpy; Python loops only over edge points. Test, commit.

### Task 4: Line art and Notes
**Files:** `core/ink.py`, `core/notes.py`, `tests/test_ink.py`

**Produces:** `line_art(sample, sheet, n, source_width, check)`, `notes(box, size, sheet, n, contrast, check)`.

- [ ] Tests against the page: threshold mask, thinned mask, line art of Sketch and Notes of the notebook agree (same lines, 0.02 mm).
- [ ] Thinning works on the list of ink pixels, all blobs at once; blobs are found from runs. Line art at 700 under 2 s, Notes at
  2000 under 4 s. Test, commit.

### Task 5: Handwriting and Word files
**Files:** `core/hand.py`, `core/docx.py`, `assets/hand/*.txt`, `tests/test_hand.py`

**Produces:** `Hand(font, size, mess, gap, seed)`, `write(text, hand, sheet) -> list of pages`, `docx_text(path)`.

- [ ] Tests: pages equal the page's for both fonts, two seeds, headings, lists and č š ž ć đ (0.001 mm); a Word file with
  headings and numbered and bulleted lists gives the same text; an emoji does not raise; nothing leaves the paper.
- [ ] Implement, test, commit.

### Task 6: From lines to G-code
**Files:** `core/plan.py`, `core/gcode.py`, `tests/test_gcode.py`

**Produces:** `make_plan(job, sheet, rack, place, machine) -> Plan` (arrays of moves), `write_gcode(plan, machine, arcs) -> Program(lines,
seconds, at)` where `at[i]` is the time after line `i`, `Program.position(seconds) -> (x, y, slot, kind)`.

- [ ] With *Back* and arcs off the output equals the page's line for line. With *Front*, a mark at the top of the picture comes out near
  Y 297 and swaps keep Y 81, 126, 171, 216. A4 to A6 lie in the front left corner.
- [ ] Every travel move is with the pen up, every Y change near the rack is at X 8 or along the L, everything is inside the bed.
- [ ] Time: Poster within 1 % of the reference walk. Implement, test, commit.

### Task 7: Talking to the plotter
**Files:** `link/usb.py`, `link/wifi.py`, `link/awake.py`, `tests/fake_marlin.py`, `tests/test_link.py`

**Produces:** `ports()`, `UsbJob(port, program, events)`, `WifiJob(host, program, events)`, both with `start, pause, resume, stop, wait` and
events `state(name, message)` and `line(index)`.

- [ ] USB tests on a pretend serial port: never more than 4 lines waiting, `ok` matched, pause finishes the queue and lifts the pen, resume
  lowers it if it was down, stop sends `M410`, pen up, `M84`; a pulled cable, a busy port, a reset board and silence each give their message.
- [ ] Wi-Fi tests with `tests/mock-esp3d.js`: same order and same messages as the page. Implement, test, commit.

### Task 8: Look and controls
**Files:** `ui/theme.py`, `ui/controls.py`, `assets/fonts/*.ttf`, `tests/test_controls.py`

**Produces:** `Theme(light|dark)`, `Key(text, kind)`, `Segments`, `Rail`, `Toggle`, `StepBar`, `Choice`, `PenDots`, `Link`, `Field`, `Stepper`, `Scroll`.

- [ ] Tests: each control works with mouse and keyboard, sends one signal per change, has a name for screen readers, and is at least the size above.
- [ ] Implement from the measurements of the approved screens, compare pictures by eye, commit.

### Task 9: The sheet
**Files:** `ui/sheet_view.py`, `ui/worker.py`, `tests/test_sheet.py`

**Produces:** `SheetView` (paper, rulers, rack, pen, zoom, pan, `show_job`, `show_time`, `slot_clicked`), `Tracer` (worker thread; newest wins).

- [ ] Tests: 0 of both rulers is at the front left; the slot in use is empty; zoom keeps the point under the mouse; two quick changes give one result, the newer.
- [ ] Implement, compare with the screens, commit.

### Task 10: The window, pictures and USB — first `.exe`
**Files:** `ui/window.py`, `ui/steps.py`, `run.py`, `build_exe.sh`, `drawing_robot.spec`, `tests/test_window.py`, `tests/exe_test.sh`

- [ ] Tests drive the window: open a picture named `š č ž.png`, change style, play, start on the pretend port, pause, resume, stop, done, plotter missing, close while drawing.
- [ ] Every screen at 1100×700, 1280×800, 1920×1040, light and dark: nothing cut off, no name missing. Compare with the design by eye.
- [ ] Build the `.exe`, run it under Wine, plot to a pretend COM5, close it. Send it to the owner. Commit.

### Task 11: Text, pens, settings, Wi-Fi
**Files:** `ui/steps.py`, `ui/dialogs.py`, `tests/test_window.py`

- [ ] Text and handwriting steps, the pen panel by the rack, the settings window with the pen library, Wi-Fi sending and following. Tests as in Task 10. Commit.

### Task 12: 3D, maps, shapes
**Files:** `core/models.py`, `core/maps.py`, `core/shapes.py`, `ui/steps.py`, `tests/test_sources.py`

- [ ] Lines equal the page's (0.05 mm) for the three models in three styles, both demo maps in both views, and a pattern of shapes; STL, OBJ, GPX, KML, TCX open; a 100,000-triangle STL turns without freezing.
- [ ] Screens in the same layout. Commit.

### Task 13: Arcs
**Files:** `core/gcode.py`, `tests/test_gcode.py`

- [ ] `fit_arcs(line, tolerance=0.05)`; every arc stays within 0.05 mm of the points it replaces, inside the bed, under 330° and over 3 points. Circles and handwriting files get smaller. Commit.

### Task 14: Finish
- [ ] README and CLAUDE.md, the unused code out of the page (its 172 tests still pass), final `.exe`, a review of the whole change. Commit, push, send.
