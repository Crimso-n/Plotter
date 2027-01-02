# CLAUDE.md: handoff for the A3 pen plotter

Read this first. It replaces rereading old chats. README.md has wiring, flashing and first-run checks.

## What this is
A home-built A3 (420×297) pen plotter, plus what drives it: a program in Python for Windows and Android phones (`desktop/`, the owner's main one since December 2026)
and the web page it grew from (`app/`). New features go into the program.
- **Mechanics** (printed by the owner, as in the 3D build guide):
  - X on two 500 mm, 12 mm rods along the long edges.
  - Y on a 382 mm Tuli 30×30 U8 beam (8 mm flat-lip slot) with POM wheels; the rods carry the beam.
  - GT2 belts with 20T pulleys.
  - MG90S servo for pen lift.
  - NC microswitch endstops: X on the front left rod support, Y on the beam's front corner block.
  - The third NEMA17 and the second servo are spares. The LED strips are not part of the robot.
- **Pen rack, L-slot type:**
  - Pick: the clamp jams onto a pen sleeve, slides along the L, then pulls out.
  - Park: the same moves in reverse. The wall strips the pen off the clamp.

## Layout
| Path | What |
|---|---|
| `desktop/` | The program in Python with PySide6, packed as one `.exe` for Windows and one `.apk` for Android. See "The Windows program" and "The program on a phone" below. |
| `app/Drawing-Robot.html` | The page: the owner's Drawing Robot app, redesigned. Single offline HTML file, vanilla JS in one IIFE. Makes the Marlin G-code and sends it over ESP3D or USB. |
| `tests/` | Node + Playwright tests of the page. `harness.js` injects a `window.__t` hook. `mock-esp3d.js` fakes the ESP3D HTTP API. |
| `firmware/marlin/` | `make_config.py` patches the official *Ender-3 / BTT SKR Mini E3 3.0* example. Built `firmware.bin` is included. |
| `firmware/esp3d/` | ESP3D 3.0 build for the XIAO ESP32-S3: flash the `-merged-dio.bin` at 0x0 (the other one boot-loops), custom partitions, notes in `BUILD.md`. |
| `test/calibrate.gcode` | 100 mm square for checking steps/mm. |
| `docs/` | Redesign spec and implementation plan (superpowers workflow). |

## Firmware facts (keep the app in sync with these)
**Marlin 2.1.2.5:**
- Build env `STM32G0B1RE_btt`. XY only, `EXTRUDERS 0`.
- 80 steps/mm (20T, 2 mm pitch, 200 steps, 1/16 microstepping).
- Bed X −29…427, Y −6…303 (frame as in the 3D design: 500 mm rods along the long edge, rods 6 mm into their holders, 30 mm single-bearing carriages).
- `NUM_SERVOS 1` on PA1; pen moves with `M280 P0 S<angle>`.
- `SERIAL_PORT 2` = TFT header to the ESP32. `SERIAL_PORT_2 -1` = USB. Both 115200.
- TMC2209 800 mA, StealthChop.

**ESP3D 3.0:**
- `DEFAULT_FW MARLIN`, CORS enabled (`ESP_ACCESS_CONTROL_ALLOW_ORIGIN`).
- Partitions: app0 and app1 at 2 MB each, SPIFFS 3968K.
- AP `ESP3D` / `12345678` at 192.168.0.1.
- UART on GPIO43 (D6, TX) and GPIO44 (D7, RX).

**Which way round** (seen from above, front at the bottom; sketch in the README):
- Machine: X0 Y0 is the paper's front left corner. X grows to the right, Y to the back. The switches are at the low ends, so the Y switch must sit at the front: with it at the back, every drawing comes out mirrored.
- App: pictures, `G`, `M` and the preview count Y down from the top of the picture, which is the back of the bed. `flipY()` turns one into the other.
- `G` stays in picture Y. `outL()` gives a line the machine's Y as it leaves the app: in `marlin()`, in `outG()` and in the G-code panel. Don't flip it anywhere else.
- `slotY()`, `laneX()`, `MK.side` and what `lane()` is given are machine coordinates. The preview draws the rack through `flipY()`: T1 at the bottom, each L down, then right.
- Every paper size lies in the front left corner, long side toward the front (`lay()` in `program()`). The Image and Plot steps say so.
- The Windows program's *Front* makes the same moves as the page. `desktop/tests/test_program.py` compares the two, so record the page again after a change to its G-code: `node desktop/tests/record.js gcode`.

**Rack geometry:** slots at X −23, slot Y = 148.5 + (n − 2.5) × spacing, spacing 45 mm (Y 81, 126, 171, 216), T1 nearest the front. From its slot each L runs 15 mm toward the front (`MK.side` −15; an old saved +15 is turned into −15), then right, out to the paper. Near the rack the pen lift hits the standing pens, so swaps change Y only at the lane X 8 (`laneX()`) or along a slot's L; `program()` routes pick/park/end through `lane()`. Homing is `G28 Y`, then `G28 X`: X first could run through the pens. It ends at X −29 Y −6, left of the rack, so a job starts (and ends) at X0 Y0 and reaches the lane in front of the rack, not across it.

## The Windows program (`desktop/`)
Same four steps, settings, styles and pen moves as the page. It draws by itself in one window and needs no browser.

**Parts** of `drawing_robot/`:
- `app.py`: start, the log, errors nobody caught. Settings and log are in `%LOCALAPPDATA%\Drawing Robot` (`settings.json`, `log.txt`).
- `core/` knows nothing of the window (numpy and Pillow only):
  - what is drawn: `picture`, `hand` (handwriting) with `documents` (.docx, .txt), `models` (STL, OBJ), `maps` (GPX, KML, KMZ, TCX), `shapes`
  - how: `styles.trace()` (Contour, Pixel, Circles), `ink` (Line art), `notes`; helpers `masks`, `parts`, `heights`, `lines`. `Lines` is one packed array of points
  - the plotter: `pens`, `sheet` (paper on the bed), `settings` (limits and choices), `program` (G-code and its times), `arcs`, `motion`
- `link/`: `usb` (COM5 at 115200, counts `ok`s; its ports come from `ports`, with pyserial, or on a phone from `phone`), `wifi` (ESP3D), `job` (what both have in common),
  `follow` (moves the pen on the screen between two answers), `awake` (no sleep while it plots).
- `ui/`: `window`, `sheet_view` (the plotter from above), `steps` (the four pages), `sources` (what each kind of thing to draw shows on Image and Style), `settings_view`,
  `work` (what is being drawn, and the job), `worker` (the thread that traces), `files` (a phone hands out addresses instead of paths), and the look: `theme`, `controls`, `overlay`.

**Rules of the design** (approved by the owner; the 8 UI skills and the Scriber design system are behind it):
- The sheet never moves: the same place on every step. Only the paper's contents and the left column (320 px) change.
- Blue marks what is chosen or moving; it isn't used as a fill for decoration. One primary button per screen. Icons always have a label. Letters 13 px or larger, Saira only.
- Every change of style shows at once: under 2 s from the picture to the finished G-code (tested), so work on whole arrays, not on one line after the other.
  Long jobs call `check()` often, so that a newer wish stops them (`Cancelled`).
- While the sheet is zoomed or dragged, the last picture of the lines moves along (`SheetView.rough`); it is painted sharp when the sheet has been still for .12 s.
- `flaws(window)` in `tests/test_window.py` looks for text that is cut off and for parts that overlap. Use it in the test of every new screen.

**G-code** (`core/program.py`): the page's moves, plus
- arcs (`core/arcs.py`): `G2`/`G3` within .05 mm of the points; `ARC_SUPPORT` is on in the flashed firmware
- `M204 S<acceleration>`, so the acceleration setting counts (the page's setting doesn't reach the plotter)
- times from the real moves (`motion.seconds()`), with .3 s for each servo move. The preview plays on them: 1× is the plotter's real speed and the others are
  multiples of it (the owner's wish), 100× is there to see a whole drawing in a minute or two
- Settings → Motors → *Y switch*: *Front* (as built) or *Back* (Y counted the other way, paper in the back left corner).

**Compared with the page:** `tests/record.js` runs the page and saves what it makes in `tests/fixtures/`; the Python tests compare with that. Different on purpose:
time estimates, playback speed (the page's 1× shows any drawing in about 30 s), broken Contour outlines mended, lines cut at the paper's edge, cleaner slices, reliefs,
moiré and maps, dashes and dots suited to the pen in Shapes.

**Tests** (482, about 50 s with 4 at a time; `pip install pytest pytest-xdist`), run in `desktop/`:
```bash
QT_QPA_PLATFORM=offscreen python -m pytest -q -n 4 --dist worksteal tests
```
`tests/fake_marlin.py` is a pretend plotter on a serial port, `tests/tour.py FOLDER` takes a picture of every screen: look at them after a change to the look.

**The `.exe`:** `desktop/build_exe.sh` on Linux with Wine, or PyInstaller with `drawing_robot.spec` on Windows (README). Then `python tests/exe_test.py FOLDER` clicks through it,
plots on a pretend COM5 and compares the drawing. The `.exe` isn't in git: send it to the owner. The versions in `requirements.txt` are the newest that also run in Wine 9;
test the `.exe` again after changing them. `licences.txt` is packed with it (Qt is LGPL, `packing.py`) and opens from Settings → This app.

## The program on a phone
The same code with fingers instead of a mouse. `theme.touch` is on then (`theme.either(mouse, finger)` picks a size or a text), and `Window.narrow` (under 600 px wide) puts the sheet
at the top and the column below it. The design rules are the same. Phones are 360 px wide upright (`QT_SCALE_FACTOR`), tablets get the PC's layout. Tests: `tour.as_phone(True)`,
the `phone` fixture, `finger()` and `on_keyboard()` in `tests/test_touch.py`, and `tests/fake_android.py`, a pretend Android for `link/phone.py`.

**What Android does differently** (each one was a fault once and has a test):
- The keyboard makes the window shorter; the window only knows `keyboard` (open or not) and then shows the column alone.
- Android takes away what the window is painted on while another app is in front. `Window.event` keeps that from Qt, which would forget what changed and that it has the keyboard.
- Half a word can be in the keyboard only (`inputMethod().commit()`). A key that a field refuses still moves the cursor.
- A finger held on a word brings up Cut, Copy and Paste only if Android knows where the field is. `Ring` tells it each time something moves.
- Android 10 doesn't say when the keyboard has closed, and Qt can miss it. `Main` lets Qt look again once the app is higher.
- A finger stays about 150 ms. A list opens as it lifts (`Select`), or it would close it again. Android says a little late that the list was touched:
  `Window._keys_to` takes the keys back from a list that has closed. *Back* closes only the open list.
- Files come as `content://…`, and there are no COM ports: `usb.system.NAMED` is off.

**Over the cable** the phone feeds the plotter. `Keeper` (Java) shows the sign "The plotter is drawing" and keeps the app going with the screen off; when the app is wiped away it stops the
drawing and waits until the pen is up. A thread that spoke to Java has to call `detach()` (`phone.start()` sees to it).

**The `.apk`:** `build_apk.py` (Linux, Python 3.14) needs no other tools like Buildozer: it fetches ready parts with fixed checksums into `.build/apk`, compiles Pillow and `android/main.c`, and packs.
Java (`android/java`: `Main`, `Keeper`) → Qt → `main.c` → Python 3.14 → `drawing_robot.app.main()`. Its PySide6 is newer than the PC's, so run the tests with both.
`android/debug.keystore` signs it: Android only installs an update with the same key, so keep that file; its password is no secret. Raise `__version__` for a new version.
The `.apk` isn't in git either. `tests/phone/README.md` tells how to try it on a simulated phone, also with a pretend plotter on its USB cable.

## The page: internals worth knowing
**Steps and navigation:**
- Four steps: `image → style → preview → plot`. `go(n)` also accepts the old names `import/design/slice/tools/export/settings`.
- Settings live in one drawer: `openSet()` / `closeSet()`.

**Pens:**
- `LIB` is the pen library: `{id,n,t,c,w,s}`, where `t` is a key of `PTYPES` (fine, ball, marker, pencil, cpencil, crayon).
- `RACK` holds 4 pen ids and `ON` the slot switches. All of it is stored in localStorage `pens`.
- `penSync()` rebuilds `PENS` (4 slots, with `w`, `s` and `t`), so the rest of the app keeps using slot indices.
- `mixFor(r,g,b)` returns the coverage per slot. It's a log-density solve with the darkest pen first; black is the darkest pen.
- Hatch spacing is width ÷ coverage. `penLook` gives preview width and opacity (strength); lines are solid, no texture.

**Tracing:**
- Colour Contour outlines go through `edgeSmooth`/`smoothLine`. With `EDG` on, `edgeLines()` adds faint edges in the darkest pen.
- Line art (`mode "line"`, `lineArt()`): `inkMask` threshold, `thinB` Guo-Hall thinning, then `chainPix`, whose paths go through `sharpLine()`: sharp turns (over 55° across 4 px) are found, each stretch is smoothed on its own, and the corner is rebuilt where the two straight arms meet. `textLines()` finds text-height blobs (letters, or whole words when blurred) on a grid up to 4× finer (≤ 2× the source pixels), thresholds them against the local paper tone, traces them without the 1-px growth, and draws dots as ticks; the coarse trace is cut out where text was found. Before looking for text it erases the coarse trace's long straight stretches (≥ 12 mm, ink nearly all along, even width ≤ 1.5 mm) from the fine image, so numbers a dimension line runs into come loose; blobs lying mostly in an erased band are slivers, and the coarse line is never cut along an erased stretch (`T.S`).
- Notes (`mode "notes"`, `notesArt()`): finds the page (biggest bright blob, holes filled, edge shaved) on a 200-px copy, crops it and scales it to fill the sheet (ignores Fit/Fill), darkness = brightest channel (so light-blue ruled and red margin lines fade), ink = darker than the local paper mean, `ruledLines()` removes printed lines (tilt found per quarter of the page, lines followed through thin pixels, kept where a stroke crosses), `killRuns()` catches long leftovers, then each blob is traced by `blobLines()` (shared with `textLines()`). Blobs touching the page edge, solid blobs (binder holes) and line fragments are dropped.

**Text source** (`src "text"`): `TXT` is the text box (`#txtIn`); lines starting `# ` are headings, `1. ` / `- ` lists. `docxText()` reads .docx with a small `unzip()` (DecompressionStream) plus styles/numbering. `hwPages(text,seed)` lays it out with the embedded single-stroke fonts `HWD` (print = EMS Felix, cursive = EMS Allure, SIL OFL, see `docs/fonts-OFL.txt`); `HW` holds font/size/mess/gap/seed. Č Š Ž Ć Đ are built in `hwGlyph()`. Messiness jitters each letter (scale, rotation, slant, baseline, wobble) from a seeded RNG, so the same seed gives the same page. `TPG` is the page drawn; `genText()` draws it in the order written (no `nn`).

**Sample pictures** (`SRC`): Sunset, Sphere, Bloom, then one per mode, each with `m` so picking it switches the mode: Poster (contour, flat colours), Sketch (line art, a dimensioned drawing with text), Notes (a ruled notebook page on a table, written with the cursive `HWD` font by `notesPic()`, built lazily through a getter because `HWD` is defined later), Wheel (pixel, hue wheel plus C/M/Y/K ramps), Moon (circles, smooth greyscale). New ones are 1200×848 (`mkA`, A3 ratio). The user's own image goes in `SRC[NSRC]`.

**Preview zoom:** `ZM`, `ZPX`, `ZPY` (canvas px). `X()`/`Y()` include them and `build()` redraws at the zoomed scale. Wheel, pinch, drag, double-click, and the `#zin`/`#zout`/`#zfit` buttons.

**Look (Scriber):** copied from the owner's simulator test app. Tokens on `:root` (light `#F1F2EE` desk, `#FBFBF8` panels, ink `#141516`, one blue `#1F35FF` as `--accent`; dark mirrors it with `#5C8FFF`). The theme layer at the end of the `<style>` block: flat cards with a hairline (radius 8), buttons are keys with a 3 px shadow that press down (primary = ink with a blue key), blue segmented choices in a recessed track, sliders as a black carriage on a graduated rail (the blue fill uses `--p`, set by a patched `value` setter and an input listener), striped switch carriages, and a step bar of numbered circles on a ticked scale. No backdrop-filter (the noGlass test). Font: Saira, embedded as base64 woff2 (SIL OFL, `docs/Saira-OFL.txt`).

**Settings data:**
- `MK` holds pen/rack/plotter settings: up, dn, wait, side, swap, trav, out, host. Saved in localStorage key `pm`.
- `MC` holds machine settings: teeth, pitch, spr=200, micro, rate, feed, acc.
- `stepsPerMm()` must show 80 to match the firmware.

**G-code output:**
- `marlin(G)` turns the app's `G0` (pen up) / `G1` (pen down) plus `M6 Tn` into Marlin code. It does modal feedrates, emits `M280` only when the pen state changes, and expands every pen swap into L-slot moves. Each pen move is `M400`, `M280 P0 S<angle>`, `G4 P<wait>`, `M280 P0 S-1`: Marlin runs M280 as soon as it reads it (no planner sync), so M400 makes the queued moves finish first, and S-1 switches the servo off afterwards so it doesn't jitter while the steppers run (the gears hold the pen). `DEACTIVATE_SERVOS_AFTER_MOVE` can't be used: Marlin only allows it with a probe or tool changer.
- `outG()` picks Marlin output when *Export for Marlin* is on, else the plain `G` lines (with the machine's Y).

**Sending:** `sendToPlotter(host, name, text, onState)` runs these checks in order:
1. Size ≤ 3.5 MB.
2. `[ESP701]` must not say processing/pause.
3. Free space from `GET /files` (an existing `drawing.gcode` counts as free).
4. Multipart `POST /files?path=/` with an 8 s stall watchdog.
5. `[ESP700]/drawing.gcode` must answer exactly `ok`.

Every failure has its own user-facing message, and the tests assert those messages word for word.

**Live monitor** (`LV`): after a successful send, `liveStart()` polls `[ESP701]json` every `LVMS` ms. ESP3D reports `processed`/`total` bytes of the file; `marlin(G,src)` records which G line made each output line, and `liveMap()` turns bytes into a line and that line into a preview distance, and the frame loop glides the preview toward that target (`LV.tgt`) at the pen's recent speed (`LV.vel`), never past 1.2 polls ahead and never backwards unless it is more than 5 % off. Pause = `[ESP701]action=PAUSE`, `M400`, pen up, servo off (remembers if the pen was down and lowers it before `RESUME`). Stop takes two taps: `ABORT`, `M410`, pen up, `M84`. Opening the Plot step probes for a running job (`liveAttach()`); the preview follows only if the current G-code is the same size as the job. The dot runs a few moves ahead of the real pen (Marlin's queue).

**USB sending** (`MK.link` "usb", Settings → Plotter → Connection): Web Serial at 115200 (Chrome/Edge on a computer). The browser can't open COM5 by name: the first Send opens the port chooser, later sends reuse `getPorts()`. `usbSend()` strips comments and streams lines counting `ok`s (max 4 in flight), filling `LV` with `usb:U` so the same live monitor, Pause and Stop work. Stop sends M410, pen up, M84. `tests/test-usb.js` fakes `navigator.serial`.

**While the preview plays:** `say(q,t)` writes a text only if it is different, and the G-code list changes only the rows that move.

**Gotcha:** the page is one big global scope. New names have clashed before (`mk`, `view`), so grep for a name before adding it.

## Working rules
- Run the tests after any change. All must pass: for the Windows program see above; for the page 200 (export 28, shell 38, settings 9, send 21, pens 30, trace 22,
  text 12, live 21, usb 19), about 50 s three at a time:
  ```bash
  printf '%s\n' export shell settings send pens trace text live usb | xargs -P 3 -I{} node tests/test-{}.js
  ```
- After a change to the page's G-code or tracing: `node desktop/tests/record.js`, then the Python tests.
- Bug fixes use TDD: write a failing test, then make it pass.
- Repo is `Crimso-n/Plotter` (public); work goes to `main`. Build sources (Marlin, ESP3D clones) live outside the repo; `.build/` is gitignored.
- After a change send the finished file in the chat (`Drawing Robot.exe` and `Drawing Robot.apk`, or the page), commit and push.
- The owner likes short, plain answers.

## Known leftovers (not done yet)
**The Windows program:** tested in Wine and against a pretend plotter only, not yet on the owner's PC. There the list of COM ports needs a look first.

**The Android app:** tried on simulated phones with Android 10 and 15, the cable with a pretend plotter. Not yet on a real phone; there the USB cable needs a look first.

**Tests of the page:**
- No test for missing-F.
- No tests for a stalled server or for playback after a resize.

**The page's looks:**
- The 860 px tap-to-close breakpoint.
- theme-color, manifest and favicon are missing.
- On a phone the preview's ruler numbers are cut off at the left and top edge.

**Hardware:** nothing tested on the real machine yet. Pen angles, steps/mm, motor directions and rack alignment all still need checking; follow README "First power-on checks".
- The Y switch isn't fitted yet (December 2026). It goes at the front, as in the 3D build guide.
