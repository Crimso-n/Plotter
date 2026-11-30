# Drawing Robot app redesign: "drafting table"

Approved by the user on 2026-11-30.

## Intent
The current UI reads as generic: brown frosted glass, blurred blobs, a peach accent and identical rounded cards.
The user wants it **clean**, and wants it to work as the control app for their A3 pen plotter. The drawing on
the sheet is the subject, so the UI stays quiet around it.

## Goals
- A distinctive, clean look with one bold element: the sheet on a cutting mat with mm rulers, and the head and pen rack live.
- A flow you can see: 4 labelled, numbered steps. Image → Style → Preview → Plot, each with a "Next" button.
- One home for settings (⚙): appearance, machine, pen lift, pen rack, plotter address.
- Steps/mm shown as the firmware counts it: 80 at 1/16 microstepping.
- **Send to plotter**: upload the Marlin G-code to ESP3D, then start it.
- Smaller exports: drop repeated feedrates.

## Non-goals and anti-goals
- No change to slicing, G-code generation or the preview engine.
- No framework or build step: it stays one offline HTML file.
- Anti-goals: glass, blobs, gradient washes, an ALL-CAPS eyebrow above every heading, identical cards, emoji as icons,
  monospace for anything except G-code.

## Approach (only sensible one)
Rebuild the markup and CSS of `app/Drawing-Robot.html` and its navigation code in place, and keep every engine
function. Rejected: a framework rewrite (adds a build step and breaks the single-file offline use).

## Visual tokens
| Token | Light | Dark |
|---|---|---|
| --bg (drafting film) | #EDF0F2 | #14171A |
| --panel | #FFFFFF | #1B1F23 |
| --ink (text) | #1D2125 | #E6E9EB |
| --pencil (secondary) | #5B646C | #9AA3AA |
| --rule | #D3D8DC | #2C3237 |
| --accent (cyan pen) | #0B7FA6 | #3BB4D8 |

- The pen inks are the only bright colours.
- Type: Instrument Sans (Google Fonts, `system-ui` fallback offline). A `ui-monospace` stack for G-code only. Sentence case.
- Radii: 6 px controls, 10 px panels. The only shadow is under the sheet.
- Motion: user-triggered transitions of 150–200 ms only. Honour `prefers-reduced-motion`.

## Layout
- **Desktop (≥ 1024 px):** a header holding the title, a step bar and ⚙. Below it, a 320 px left column with the step's
  controls and a Next button, the sheet in the middle, and a right column with G-code and stats on steps 3 and 4.
- **Phone:** header, labelled step bar, sheet, step controls, and a sticky Next/primary button. No horizontal scroll at 375 px.
- Step contents:
  1. Image: source type (Image / Shapes / 3D / Map) and its picker, plus paper size and orientation.
  2. Style: mode, ink, picture fit, pens on and off, sliders, then Slice.
  3. Preview: play and scrub, speed, pen chips, live stats.
  4. Plot: Send to plotter, Save .gcode, Copy G-code, plus job stats and estimated time.
- ⚙ settings panel: Appearance; Machine (pulley teeth, microsteps, steps/mm readout, draw, travel and acceleration);
  Pen lift (angles, wait); Pen rack (distance, spacing, L slide, swap speed); Plotter (address, Marlin export toggle).

## Send to plotter
- ESP3D 3.0 accepts `POST /files?path=/` (multipart upload) and `GET /command?cmd=[ESP700]/<file>` (streams the file to Marlin).
- The ESP3D rebuild needs:
  - `ESP_ACCESS_CONTROL_ALLOW_ORIGIN`, so the app works from a file or another host
  - a custom 8 MB partition table (~3.9 MB LittleFS)
- The address defaults to `esp3d.local`. Show clear states (Uploading n %, Started, Failed: reason) in the interface's voice.

## Quality floor (UI UX Pro Max pre-delivery checklist)
- 4.5:1 text contrast
- 44 px touch targets
- visible focus
- aria-labels on icon buttons
- reduced motion
- 375 / 768 / 1024 / 1440 px with no horizontal scroll
- SVG icons only

## Left to the builder
Exact spacing values, icon drawings, ruler tick density, and the copy for helper text. Follow the ux-copy rules:
active verbs, and the same name for an action throughout.
