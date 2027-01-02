# A3 Pen Plotter

| Part | What runs on it |
|---|---|
| BTT SKR Mini E3 V3.0 | Marlin 2.1.2.5, XY only, pen-lift servo, `firmware/marlin/firmware.bin` |
| Seeed XIAO ESP32-S3 | ESP3D 3.0 Wi-Fi bridge, `firmware/esp3d/esp3d-xiao-esp32s3-merged-dio.bin` |
| Your Windows PC | `Drawing Robot.exe`, the program in `desktop/` (Python): sends over the USB cable or Wi-Fi |
| Your Android phone | `Drawing Robot.apk`, the same program as an app |
| Any other phone | `app/Drawing-Robot.html`, the same four steps as a web page |

## Machine layout the firmware expects

Seen from above, with the front of the plotter (where you stand) at the bottom:

```
                        back: motors and electronics

     rack               X0 Y297                                  X420 Y297
                           +-----------------------------------------+
   +-------+               |                                         |
   | T4    |  Y 216        |                   A3                    |
   |  └──> |               +- - - - - - - - - - - - - - -+           |
   | T3    |  Y 171        |                             |           |
   |  └──> |               |                             |           |
   | T2    |  Y 126        |             A4              |           |
   |  └──> |               |    (A5 and A6 lie in the    |           |
   | T1    |  Y 81         |        same corner)         |           |
   |  └──> |               |                             |           |
   +-------+               |                             |           |
   slots at X -23          +-----------------------------------------+
                        X0 Y0                                    X420 Y0

   X switch at X -29,                    Y switch at Y -6,
   on the front left rod support         on the beam's front corner block

                        front: you stand here
```

- **X (456 mm of travel)** runs on the two 500 mm, 12 mm rods along the long edges. X grows to the right, away from the rack.
- **Y (309 mm of travel)** runs on the Tuli 30×30 beam (382 mm) with the POM wheels. Y grows to the back, away from you.
  The wheels ride on the 8 mm slot edges: fine for pen loads, but set the eccentric nuts snug.
- **Paper** of every size goes in the front left corner, long side toward you. The top of a picture is at the back, so it reads normally from the front.
- **Rack:** T1 is the slot nearest the front. From each slot the L runs 15 mm toward the front, then right, out to the paper.
  The positions come from the app (Settings → Pen rack). Slot Y = 148.5 + (n − 2.5) × spacing.
- The third NEMA 17 and the second MG90S are spares.

## Wiring (SKR Mini E3 V3.0)

| Thing | SKR connector | Notes |
|---|---|---|
| PSU 12 V or 24 V | POWER in | Steppers run off this. |
| X motor | XM | |
| Y motor | YM | |
| X endstop | X-STOP | Microswitch **COM → GND, NC → SIG** (V pin unused). Pressed = open = HIGH. A broken wire reads as "pressed", so homing stops safely instead of crashing. |
| Y endstop | Y-STOP | same |
| MG90S pen lift | Z-PROBE header, bottom 3 pins (PA1, PWR, GND) | orange = signal on PA1, red = 5 V on PWR, brown = GND on the bottom GND. Picture: `docs/servo-wiring.png`. |
| XIAO ESP32-S3 | TFT header (picture: `docs/esp-wiring-tft.png`) | SKR **5V → XIAO 5V**, GND → GND, SKR **TX → XIAO D7 (RX)**, SKR **RX → XIAO D6 (TX)**. Don't also power the XIAO from USB-C while it's on the 5 V pin unless you're flashing it. |
| PC | SKR USB-C | |

## Flashing

**SKR:** copy `firmware/marlin/firmware.bin` to a FAT32 microSD as `firmware.bin`, put it in the SKR, power on.
After about 20 s the file is renamed to `FIRMWARE.CUR`. Then send `M502` and `M500` once to load the new defaults into EEPROM.

**XIAO ESP32-S3:** open https://espressif.github.io/esptool-js/ in Chrome. Hold BOOT while plugging in the USB-C cable,
connect, and flash `esp3d-xiao-esp32s3-merged-dio.bin` at address **0x0** (tick Erase all). Use the `-dio` file: the QIO one boot-loops on a real XIAO (`ets_loader.c 78`). After a reboot it opens a Wi-Fi network
called **ESP3D** (password `12345678`). Join it, and the page opens by itself, or go to http://192.168.0.1. On the first visit ESP3D asks you
to upload its web UI: use `firmware/esp3d/index.html.gz` (ESP3D-WEBUI 3.0, Printer3D/Marlin build, GPL-3.0, from luc-github/ESP3D-WEBUI). Then set your home
Wi-Fi under Settings. Set the serial baud to 115200 if it asks. The plotter can store jobs of up to about 3.9 MB.

## First power-on checks (send over USB with Pronterface, or the ESP3D terminal)

1. `M119`: both endstops `open`. Press each switch by hand and they should read `TRIGGERED`.
2. `G91` then `G1 X10 F600` and `G1 Y10 F600`: X should move **right, away from the rack**, Y **to the back, away from the Y switch**.
   If one goes the wrong way, flip `INVERT_X_DIR`/`INVERT_Y_DIR` in `make_config.py` and rebuild, or turn the motor plug around. Finish with `G90`.
3. `G28 Y`, then `G28 X`: homes to the front left. Always Y first: homing X level with the rack would hit the pens in it. Then `M114` should report X-29 Y-6.
4. Pen angles: try `M280 P0 S90`, `M280 P0 S30` and so on. Note the angle where the pen just clears the paper (up) and where it
   presses lightly (down). Put both into the app: ⚙ Settings → Pen lift.
5. Plot `test/calibrate.gcode` with a pen held in the clamp. Measure the square. Side ≠ 100 mm → new steps/mm =
   80 × 100 / measured, then `M92 X.. Y..` and `M500`.
6. Paper offset: if the square isn't 50 mm from the paper's front left corner, the endstop positions differ from the
   rack sketch. Change `X_MIN_POS`/`Y_MIN_POS` in `make_config.py` and rebuild, or use `M206 X.. Y..` + `M500`.
7. Tool rack, **with no pens in it**: for each slot send `G0 X8`, then `G0 Y81` (126, 171, 216), then `G0 X-23`, and check that the clamp
   lines up before letting a job do pen swaps. Y 81 must be the slot nearest the front. Always go back to X 8 before changing Y.
8. First drawing: write a word with **Text**. Standing at the front, you must be able to read it normally. If it's mirrored, Y 0 is at
   the back: the Y switch must sit at the front, as in the sketch above.

## The Windows program

`Drawing Robot.exe` is a single file for Windows 10 and 11. Put it anywhere and double-click it; nothing has to be installed. The first time, Windows
may warn about an unknown publisher: click **More info**, then **Run anyway**.

The window is the plotter seen from above, with its front at the bottom. Paper, rulers and pen rack stay in the same place on every step:

1. **Image**: a picture, text (typed, or from a Word or text file), a 3D model (STL, OBJ), a map around a route (GPX, KML, KMZ, TCX), or shapes. Drop a file
   anywhere on the window or try one of the samples. The paper size is chosen here too.
2. **Style**: how it is drawn. Every change shows at once, there is no Slice button.
3. **Preview**: plays the drawing and shows its G-code. The time is worked out from the moves the plotter really makes. At **1×** the pen goes as fast as on the
   plotter; 2×, 5×, 25× and 100× are that many times faster.
4. **Plot**: says what to get ready, sends the drawing, and then shows where the pen is, with **Pause** and **Stop**. Over USB the window has to stay open until the
   drawing is done. Over Wi-Fi the plotter draws by itself.

- **Connection:** set to the USB cable on COM5 at 115200. Change it under **Settings → Connection**, where you can also test it. Close Pronterface first: only one
  program can use the port.
- **Pens:** click a pen in the rack on the screen to put another one there or to switch the slot off. All your pens are under **Settings → Pens**.
- **Pen angles** from the first power-on checks go into **Settings → Pen lift**.
- The settings and a list of errors are kept in `%LOCALAPPDATA%\Drawing Robot`.

Its G-code makes the same moves at the rack as the page's (see below). Curves are sent as arcs (`G2`/`G3`), so files with many of them are about half as large, and
`M204` sends the acceleration from the settings.

**Run it from its source** (Python 3.12):

```bash
cd desktop
python -m pip install -r requirements.txt
python run.py
```

**Build the `.exe`** on Windows, into `desktop/dist`:

```bash
cd desktop
python -m PyInstaller --noconfirm drawing_robot.spec
```

On Linux `desktop/build_exe.sh` does the same with Wine.

**Tests:** `python -m pytest tests` in `desktop`. On Linux put `QT_QPA_PLATFORM=offscreen` before it, so that no window opens.

## The app for Android phones

`Drawing Robot.apk` is the same program, laid out for a phone: the sheet at the top, and below it what you choose. It needs Android 10 or newer (64 bit).

**Install it:** put the file on the phone and tap it there. It isn't from the Play Store, so the phone asks whether you allow apps from this source, and Play Protect may
ask too. A newer version goes over the old one and keeps your settings.

- **USB cable:** the plotter's cable needs a USB-C adapter (OTG) to fit into the phone. Put it in and tap **OK** when the phone asks about the USB device. The phone
  sends the drawing line by line, so the cable has to stay in until it is done. Meanwhile you can use other apps or switch the screen off. Don't wipe the app away: the
  pen goes up then and the drawing ends.
- **Wi-Fi:** the same as on the PC. The plotter draws by itself and doesn't need the phone.
- Before the first drawing over the cable, Android 13 and newer ask whether the app may send notifications. It is for one sign, *The plotter is drawing*.
- Two fingers or a double tap zoom the sheet, one finger moves it. The phone's **Back** goes one step back.

**Build it** on Linux, into `desktop/dist` (what it needs is at the top of the file; the first time it downloads 1 GB and takes 4 GB of disk):

```bash
cd desktop
python3.14 build_apk.py
```

## Drawing workflow (the page)

Open `app/Drawing-Robot.html` in a browser on your phone or PC. It works offline. Four steps run along the top:

1. **Image**: choose a picture, draw shapes, or load a 3D model or a route, then pick the paper size and orientation. The app reminds you where to lay the paper: front left corner, long side toward you.
   - **Text**: open a Word (.docx) or .txt file, or type or paste text. Lines starting with `#` become headings, and `1.` or `-` start lists. It's written in a single-stroke handwriting font (Print or Cursive) where every letter comes out a little different (**Messiness**). **New handwriting** reshuffles it, and long text flows onto several pages (pick the page on the Style step). Fonts: SIL Open Font License, see `docs/fonts-OFL.txt`.
2. **Style**: choose a style, set contrast/ink/detail, pick which pen sits in each rack slot (T1–T4) and switch slots on or off, then **Slice**.
   - **Contour**: colour areas with smooth outlines. *Edge lines* (on by default) also draws faint edges, such as metal shafts, as single clean lines.
   - **Line art**: for sketches and technical drawings. Every dark line is drawn once, along its centre. Small text and numbers are found and traced on a finer grid, so they survive at low detail.
   - **Notes**: for a photo of handwritten notes. It finds the page and fills the sheet with it, ignores the table, binder holes, shadows and the printed ruled/margin lines, and traces every pen stroke once. Best with dark pen; set the paper to portrait for a portrait page.
   - **Pixel** and **Circles**: hatched cells and spirals.
   Colours are mixed from the pens actually loaded, so dark areas use your darkest pen and a red or brown pen mixes correctly.
   Hatch spacing follows each pen's width.
3. **Preview**: watch the exact pen path on the sheet, seen from above with the front at the bottom. The mm rulers count from the front left corner, like the machine, and the rack is drawn to scale. Zoom with the + / − buttons, the mouse wheel, a pinch or a double-click; drag to move around. **Fit** shows the whole sheet.
4. **Plot**: **Send to plotter** uploads the job to the ESP3D (up to 3.5 MB) and starts it. Status messages say
   what's happening: uploading %, started, or what went wrong. **Save .gcode** and **Copy G-code** are there too.

Everything else lives under ⚙ Settings:
- **Appearance:** light/dark theme and preview options.
- **Pens:** your pen library. Each pen has a name, any colour, and a type: Fineliner, Ballpoint, Marker, Pencil,
  Coloured pencil or Crayon. The type sets width, strength (how dark one pass gets, shown as opacity in the preview).
  Width and strength can be fine-tuned per pen. A pen loaded in the rack can't be deleted.
- **Machine:** pulley teeth, microsteps (the steps/mm readout matches the firmware: 80 at 1/16), speeds and acceleration.
- **Pen lift:** servo angles and wait time.
- **Pen rack:** distance, slot spacing, L-slot slide and swap speed.
- **Plotter:** ESP3D address (default `esp3d.local`; use the IP if your phone can't resolve `.local`) and the *Export for Marlin* toggle.

What the Marlin G-code contains (always used by *Send to plotter*, and by Save/Copy while *Export for Marlin* is on):
- `M280 P0 S<up/down>` + `G4` wait, only when the pen state changes (the app's `G0` = up, `G1` = down)
- Y counted from the front, so the top of the picture is at the back (Y 297 on A3)
- feedrates, written only when they change
- `G28 Y`, then `G28 X` at the start, `M84` at the end
- every `M6 Tn` expanded into L-slot moves:
  - **pick:** clamp in at the slot (X −23) → slide along L by *Slide along L* (−15 mm, toward the front) → pull out to the lane at X 8
  - **park:** go to the L opening → in to X −23 → slide back to the slot → pull out, so the wall strips the pen off the clamp.
  Near the rack Y only changes at X 8 or along the L, so the lift never sweeps across the standing pens.
  The pen is lifted for the whole swap, so build the rack at pen-up height.

Other ways to run a saved file: USB through Pronterface/Printrun at 115200, or the SKR's microSD with `M23 drawing.gcode` + `M24`.

### Tests of the page
```bash
for t in export shell settings send pens trace text live usb; do node tests/test-$t.js || break; done
```
They need Node and Playwright with Chromium. `tests/mock-esp3d.js` stands in for the plotter.

**Watching a job:** after **Send to plotter**, the Plot step shows the job live: progress, time left, the pen's position on the preview, and **Pause** / **Stop** (tap Stop twice). Pause lifts the pen; Resume puts it back down. If you reopen the app during a job, the Plot step finds it again.

**Sending over USB (no ESP):** in the app, Settings → Plotter → Connection → **USB cable**. Use Chrome or Edge on the computer, close Pronterface, plug in the SKR, then press **Send to plotter** and pick the plotter's port (e.g. COM5) once; the app remembers it. Speed is fixed at 115200. Keep the page open until the drawing finishes.

## Rebuilding Marlin

```bash
git clone -b 2.1.2.5 https://github.com/MarlinFirmware/Marlin
git clone -b release-2.1.2.5 https://github.com/MarlinFirmware/Configurations
cp "Configurations/config/examples/Creality/Ender-3/BigTreeTech SKR Mini E3 3.0/"Configuration*.h Marlin/Marlin/
python3 firmware/marlin/make_config.py Marlin/Marlin/Configuration.h Marlin/Marlin/Configuration_adv.h
cd Marlin && pio run -e STM32G0B1RE_btt     # -> .pio/build/STM32G0B1RE_btt/firmware.bin
```

Key settings, all in `make_config.py`: 80 steps/mm, 150 mm/s max, 800 mA TMC2209 (StealthChop), bed X −29…427 / Y −6…303,
NC endstops, 1 servo, serial over USB + TFT UART at 115200, no heaters/extruder/Z.
