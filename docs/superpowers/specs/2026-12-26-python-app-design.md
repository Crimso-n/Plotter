# Drawing Robot for Windows: a program in Python, as one .exe

Status: approved by the owner on 2026-12-26 (look: 20 screens on the design page; way of building: Python with PySide6).

## Why
The plotter is driven from a web page today. The owner wants a real program: written in Python, started from one `.exe`,
talking to the board on COM5 at 115200 without a browser in between, and with a cleaner look. The page stays for the phone.

## Goals
1. One `Drawing Robot.exe` for Windows 10 and 11. Nothing to install, works offline.
2. Everything the page can do: pictures (five styles), text and Word files as handwriting, 3D models, maps, shapes, all paper
   sizes, the pen library and rack, the preview, saving G-code, sending over USB and Wi-Fi, pause, stop, following the job.
3. USB is the normal way: COM5 at 115200 is filled in, other ports are found by name.
4. The new look (below). The owner's eight UI skills and the Scriber design system are the yardstick.
5. The same picture with the same settings gives the same drawing as the page, except for the fixes listed below.
6. Smaller G-code: runs of short lines that lie on a circle become arcs (`G2`/`G3`; `ARC_SUPPORT` is on in the firmware).

## Fixed on purpose (differs from the page)
- **Mirroring.** Pictures have Y 0 at the top, but on the machine in the 3D build guide the Y switch and Y 0 are at the
  front. The picture is turned over in the G-code (`Y = paper height − Y`, so 297 − Y on A3); rack moves are already in machine
  coordinates and stay. Smaller paper lies in the front left corner. A setting says where the Y switch is (*Front*, the default,
  or *Back*); with *Back* nothing is turned over.
- **See-through pictures** get a white background; the page made it black.
- **Time.** The estimate is worked out from the G-code that is really sent, with servo waits and the real travel speed.
- **Double outlines in Contour.** A colour group that is hardly ever solid is only blur along an edge; its pixels go to the
  nearest solid colour. Then a border pixel whose colour lies between two neighbours goes to the closer one.

## Not in this version
A Mac or Linux package, automatic updates, vector import, more than four slots, drawing from a camera.

## Would be a failure even if it "works"
- The window freezes while a drawing is worked out, or a style change takes longer than about 2 s at the default detail.
- The pen drags over the paper after Stop, a lost cable, or closing the window.
- G-code outside X −29…427, Y −6…303, or a pen swap that does not go through the lane at X 8.
- A problem is shown as a code or in English only a programmer understands.

## Approaches
| Way | For | Against |
|---|---|---|
| **PySide6 (chosen)** | A real desktop program, all Python, everything can be drawn exactly like the design, sharp on any screen. | About 60 MB. |
| pywebview around the page | Quickest. | The program would still be JavaScript, not Python. |
| Tkinter | Small file. | Cannot draw this look (no smooth lines, no see-through, blurry on large screens). |

The owner asked for the program itself to be in Python, which rules out the second way; the look rules out the third.

**Versions:** Python 3.12, PySide6-Essentials 6.8.3 (long-term support), numpy 1.26.4, Pillow, pyserial, PyInstaller. Newer Qt
and numpy need Windows files that Wine lacks, so they could not be tested here as shipped.

## The look
- **The sheet stays put.** The window is the plotter seen from above with the front at the bottom. Paper, rulers and rack stay
  in the same place on every step; only what is on the paper and the left column change.
- Left column 320 px: step bar (Image, Style, Preview, Plot), heading, controls, one main button at the bottom. On low windows
  only the middle scrolls. Over the sheet: zoom on the left, port and Settings on the right. Under it: the player, on Preview only.
- Rulers count from the front left corner: X along the bottom, Y on the right with 0 at the bottom. Blue marks show where the pen is.
- The rack is drawn true to the printed part, slot 4 at the top, slot 1 at the bottom. The slot of the pen in use is empty.
- Style changes show at once; there is no Slice button. Contrast, ink, outlines and edge lines are under *More options*.
- Clicking a pen in the rack opens a small panel beside its slot. The library is in Settings. A pen that is in the rack cannot be deleted.
- Scriber: Saira, one blue (`#1F35FF`, dark `#5C8FFF`), desk `#F1F2EE`, panels `#FBFBF8`, ink `#141516`; keys with a 3 px edge that
  press down in 80 ms; no shadows, gradients or glass. Spacing 4, 8, 12, 16, 24, 32. Text 28, 20, 15 and 13 px, never smaller.
- Mouse controls are 36 px high, main buttons 44 px plus the key. A button that cannot act yet is flat grey.
- Everything works with the keyboard, has a visible focus ring and a name for screen readers.
- Every message says what happened and what to do next.

## Parts
```
desktop/
  drawing_robot/
    core/   no window code: settings, pens, sheet, pictures, tracing, handwriting, shapes, models, maps, job, G-code, time
    link/   talking to the plotter: USB (pyserial), Wi-Fi (ESP3D)
    ui/     the window: theme, controls, sheet, steps, settings
    assets/ fonts, samples, icon
  tests/
  build_exe.sh, README.md
```
- `core` takes plain numbers and arrays and gives back lines in millimetres, so it can be tested without a window.
- Tracing and drawing the result run in a worker thread; a newer change cancels the older one.
- Settings are a JSON file in the user's application data folder. A broken file is put aside and defaults are used.

## Sending
- **USB:** same method as the page: comments stripped, at most 4 lines waiting for their `ok`, a control line can jump the queue.
  Pause finishes the queue, lifts the pen and remembers if it was down. Stop sends `M410`, pen up, `M84`. The computer is kept
  awake while it draws. Closing the window while it draws asks first.
- **Wi-Fi:** the page's order of checks and its messages, then following the job through `[ESP701]json`.

## How it is checked
- **Against the page:** a test script runs the page in a browser, saves the pixels it traces and the lines it makes, and the
  Python code must make the same lines from the same pixels. Text, shapes, models and maps are compared the same way.
- **G-code:** limits, pen up on every travel move, swaps through the lane, nothing mirrored, arcs within 0.05 mm of the lines.
- **Sending:** a pretend Marlin on a serial port and the pretend ESP3D from the page's tests.
- **Window:** every screen is drawn at 1100×700, 1280×800 and 1920×1040, light and dark, and compared with the design by eye;
  a check looks for cut-off text, small targets and missing names.
- **The .exe itself** is started under Wine, plots to a pretend COM5 and is closed again. A real Windows computer and the real
  plotter can only be checked by the owner.

## Order of work
Drawing engine → window with the four steps, pictures and USB (first `.exe`) → text, Wi-Fi, pens and settings → 3D, maps and
shapes → arcs → notes in README and CLAUDE.md, and the unused code taken out of the page.
