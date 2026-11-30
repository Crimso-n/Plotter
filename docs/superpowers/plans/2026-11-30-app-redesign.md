# Drawing Robot "Drafting Table" Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Re-skin and re-flow `app/Drawing-Robot.html` into the approved "drafting table" design. Add one settings home,
a correct steps/mm readout, smaller G-code and a working "Send to plotter" over ESP3D.

**Architecture:** Single offline HTML file. All engine functions (slicing, `program`, `marlin`, preview drawing)
stay as they are. Markup, CSS and the navigation/settings code get rewritten. Tests run with Node + the preinstalled Playwright
against a test copy whose closing `})();` gets a `window.__t = {...}` hook injected (`tests/harness.js`).
ESP3D gets a rebuild with CORS and a bigger LittleFS.

**Tech Stack:** Vanilla HTML/CSS/JS, Playwright (Chromium), PlatformIO (ESP3D 3.0, esp32s3).

**Spec:** `docs/2026-11-30-app-redesign-design.md`

## Global Constraints
- Colour tokens exactly: light `--bg #EDF0F2 --panel #FFFFFF --ink #1D2125 --pencil #5B646C --rule #D3D8DC --accent #0B7FA6`;
  dark `#14171A #1B1F23 #E6E9EB #9AA3AA #2C3237 #3BB4D8`.
- Font: Instrument Sans with a `system-ui` fallback. `ui-monospace` only inside the G-code list. Sentence case, no all-caps labels.
- Radii: 6 px controls, 10 px panels. The only shadow is under the sheet. No backdrop-filter, blobs or gradients.
- Transitions 150–200 ms, user-triggered only. `prefers-reduced-motion: reduce` sets them to 0.
- Touch targets ≥ 44×44 px. Every icon-only button has an `aria-label`. `:focus-visible` outline 2 px `--accent`.
- No horizontal scroll at 375, 768, 1024 or 1440 px widths.
- Step names: "Image", "Style", "Preview", "Plot". Primary action names: "Slice", "Send to plotter", "Save .gcode", "Copy G-code".
- The project is not a git repo: "checkpoint" = copy the file to `app/.checkpoints/<task>.html`.

## Review Focus
- Plotter unreachable or wrong address → "Send to plotter" shows "Can't reach the plotter at <host>. Check it's on the same Wi-Fi." within 8 s and does not hang.
- Send pressed before slicing → shows "Slice something first", no request sent.
- Very large job (> 3.5 MB) → refuses with "This job is too big for the plotter's storage (n MB of 3.5 MB). Lower the detail." before uploading.
- Theme switch while on step 3 → the preview canvas redraws in the new colours (no stale dark sheet).
- Phone rotated or resized mid-playback → the layout reflows without horizontal scroll and playback continues.

---

### Task 1: Test harness + compact Marlin G-code

**Files:**
- Create: `tests/harness.js` (exports `openApp(viewport) -> {page, errors}`: writes `tests/.tmp/app.html` with the hook injected before the last `})();`, opens it, waits 3500 ms)
- Create: `tests/test-export.js`
- Modify: `app/Drawing-Robot.html` (`marlin()`)

**Interfaces:**
- Produces: `window.__t = { program, marlin, G:()=>G, MK, MC, go, setTheme }` (the later tasks extend this hook, they never rename it). The test runner is `node tests/<file>.js`, which exits 1 on a failed assert.

- [ ] **Step 1: Write the failing test** `tests/test-export.js` → `exportCompact`: slice the default image. Then `out=__t.marlin(__t.G())`:
  - assert no two consecutive motion lines with the same `F` value carry `F` twice in a row (modal feedrate)
  - assert every `G0` comes after a pen-up line before the next `M280 … S<dn>`
  - assert all X in [-35,425] and all Y in [-5,300]
  - assert `out.join("\n").length` is less than 0.9 × the length before this task (record that baseline in the test as 2,114,612 bytes, measured before the change on the default "Sunset" pixel slice)
- [ ] **Step 2: Run** `node tests/test-export.js`. Expected: FAIL on the modal-F assert.
- [ ] **Step 3: Implement** in `marlin()`: track `lastF` and append ` F…` only when it changes. Reset `lastF` after every `G28` and swap block.
- [ ] **Step 4: Run.** Expected: PASS, with zero page errors.
- [ ] **Step 5: Checkpoint** to `app/.checkpoints/t1.html`.

### Task 2: Tokens, shell and step navigation

**Files:**
- Modify: `app/Drawing-Robot.html` (`<style>` replaced whole; header/nav markup; `show(n)` navigation code at the old `go(n)`/`isV` area)
- Create: `tests/test-shell.js`

**Interfaces:**
- Consumes: the Task 1 hook.
- Produces: `go(step)` where step ∈ `"image"|"style"|"preview"|"plot"`. It is exposed on the hook. Old internal screen ids map: import+design→image, tools+slice→style, preview→preview, export→plot.

- [ ] **Step 1: Write the failing test** `tests/test-shell.js`:
  - `stepBar`: 4 buttons with visible text `["Image","Style","Preview","Plot"]` and `aria-current="step"` on the active one
  - `noHScroll`: at widths 375/768/1024/1440, `document.documentElement.scrollWidth <= innerWidth`
  - `tokens`: `getComputedStyle(root).getPropertyValue('--accent').trim()==='#0B7FA6'` in light mode
  - `contrast`: WCAG ratios ink/bg, pencil/bg, pencil/panel and accent-on-panel are ≥ 4.5 in both themes
  - `labels`: every `button` either has text content or an `aria-label`
  - `targets`: every visible button's box is ≥ 44×44 on 375 px
  - `noGlass`: no element has a computed `backdrop-filter` other than `none`, and there are no `.blob` elements
  - `nextFlow`: clicking the Next button on Image lands on Style, and Style's primary button reads "Slice"
- [ ] **Step 2: Run** `node tests/test-shell.js`. Expected: FAIL on stepBar.
- [ ] **Step 3: Implement.** Replace the CSS with token-based styles per the Global Constraints. Header = title + step bar + ⚙. The desktop grid is `320px 1fr 340px`, and the right column shows only on preview and plot. The phone stack is header, step bar, stage, controls, with a sticky primary button. Move the existing controls (source tabs, thumbs, design panel, paper pill → Image; mode cards, ink/picture toggles, sliders, pen list → Style; playback, pen chips, stats → Preview; xgrid + actions → Plot) into the step panels by DOM re-parenting, keeping their ids so engine code still binds. Remove the old bottom `nav`, the `.blob` divs, the dk/phone re-parenting (`toPhone`, `mv`) and the `TITLES` sub-header logic that they replace.
- [ ] **Step 4: Run.** Expected: PASS. Then take screenshots at 375 and 1440 in each step and both themes, and review them against the spec. Fix anything that reads as generic before moving on.
- [ ] **Step 5: Checkpoint** `t2.html`.

### Task 3: The sheet as hero (mat, rulers, live head)

**Files:**
- Modify: `app/Drawing-Robot.html` (the stage drawing function that paints the board, rack and head; it is the function containing `pen(ctx,slotX()…`)
- Modify: `tests/test-shell.js` (add `rulers`)

**Interfaces:**
- Consumes: the tokens from Task 2, read with `getComputedStyle` at draw time, so the theme switch redraws (Review Focus 4).

- [ ] **Step 1: Failing test** `rulers`. With the canvas on step 3, sample the pixels of the top 14 px band above the sheet's left edge. Assert at least 10 tick-coloured pixels (`--pencil`). After `__t.setTheme('dark')`, assert the sheet background pixel differs from the light-mode capture.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
  - Mat fill `--bg` with a 10 mm grid in `--rule`.
  - mm rulers on the top and left edges: 10 mm minor and 50 mm major ticks, labelled every 50 in `--pencil`.
  - Sheet `#FFFFFF` (dark: `#F2F2EE`, the paper stays paper) with the single shadow.
  - Head ring in `--ink` and rack slots in `--rule`. Pen inks unchanged.
  - Redraw on theme change.
- [ ] **Step 4: Run.** Expected: PASS. Review screenshots.
- [ ] **Step 5: Checkpoint** `t3.html`.

### Task 4: One settings home + correct steps/mm

**Files:**
- Modify: `app/Drawing-Robot.html` (`setUI`, `mUI`, `mach`, the `MC` defaults/persistence; remove the `.mach` pulley block from Plot)
- Create: `tests/test-settings.js`

**Interfaces:**
- Produces: `MC.micro` (default 16, persisted in `ps`). `stepsPerMm() = MC.spr*MC.micro/(MC.teeth*MC.pitch)`. `mach().vmax` stays in mm/s, using full-step `MC.rate` unchanged.

- [ ] **Step 1: Failing test:**
  - `settingsSections`: opening ⚙ shows headings `["Appearance","Machine","Pen lift","Pen rack","Plotter"]` in that order
  - `stepsReadout`: the Machine readout contains "80 steps/mm" at the defaults, and "160 steps/mm" after setting microsteps to 32
  - `noPulleyOnPlot`: there is no `#tm`/`#tp` on the Plot step
  - `persist`: change the pen-down angle to 35, reload, and it's still 35
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.** ⚙ opens a right-side sheet (full-screen on phones) built by `setUI` with the five sections.
  - **Appearance:** theme, travel lines, auto-play, default speed, follow G-code.
  - **Machine:** pulley teeth, microsteps (8/16/32 segmented), a read-only steps/mm line, draw speed, travel speed, acceleration.
  - **Pen lift:** up angle, down angle, servo wait.
  - **Pen rack:** distance from sheet, slot spacing, slide along L, swap speed.
  - **Plotter:** address (text field, default `esp3d.local`), "Export for Marlin" toggle.
  - The Paper tab content moves to the Image step.
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Checkpoint** `t4.html`.

### Task 5: ESP3D rebuild (CORS + 3.9 MB storage)

**Files:**
- Create: `firmware/esp3d/partitions_8MB_bigfs.csv`:
  ```
  # Name,Type,SubType,Offset,Size
  nvs,data,nvs,0x9000,0x5000
  otadata,data,ota,0xe000,0x2000
  app0,app,ota_0,0x10000,0x200000
  app1,app,ota_1,0x210000,0x200000
  spiffs,data,spiffs,0x410000,0x3E0000
  coredump,data,coredump,0x7F0000,0x10000
  ```
- Modify: `.build/ESP3D/esp3d/configuration.h` (add `#define ESP_ACCESS_CONTROL_ALLOW_ORIGIN`), `.build/ESP3D/platformio.ini` (`board_build.partitions` → the csv above)
- Modify: `firmware/esp3d/BUILD.md`, regenerate the `esp3d-xiao-esp32s3-merged.bin`

- [ ] **Step 1: Check.** `grep ESP_ACCESS_CONTROL_ALLOW_ORIGIN` shows it commented out (current state).
- [ ] **Step 2: Implement** the two config changes, then run `pio run -e xiao-esp32s3`. Expected: SUCCESS, with the app under 2 MB.
- [ ] **Step 3: Verify.** `python3 -m esptool image_info` on the app is fine. Read the partition table back from the merged bin (`gen_esp32part.py` on offset 0x8000) and check that spiffs size is 0x3E0000. Then merge again as before.
- [ ] **Step 4: Update** BUILD.md (three changes listed) and the README flashing note ("plotter storage ≈ 3.9 MB").

### Task 6: Send to plotter

**Files:**
- Modify: `app/Drawing-Robot.html` (Plot step actions; new `sendToPlotter`)
- Create: `tests/mock-esp3d.js` (Node `http` server on a random port; records requests; `/files` POST → `{"status":"ok"}` JSON with an `Access-Control-Allow-Origin: *` header; `/command` → `ok`; `mode:"down"` → closes sockets)
- Create: `tests/test-send.js`

**Interfaces:**
- Produces: `async sendToPlotter(host:string, name:string, text:string, onState:(msg:string)=>void) -> boolean`. It does `POST http://<host>/files?path=/` (multipart field `myfile[]`, filename `/<name>`), then `GET http://<host>/command?cmd=[ESP700]/<name>`, with an 8 s `AbortController` timeout per request. The file name is `drawing.gcode`.

- [ ] **Step 1: Failing tests** `tests/test-send.js` against the mock, with the address set to `127.0.0.1:<port>`:
  - `sendHappy`: requests are POST `/files?path=/` with a body containing `drawing.gcode` and `M280 P0`, then GET `/command?cmd=%5BESP700%5D/drawing.gcode`; the UI ends on "Started on the plotter"
  - `sendUnreachable`: with the mock down, the UI shows "Can't reach the plotter at 127.0.0.1:<port>. Check it's on the same Wi-Fi." within 9 s
  - `sendNotSliced`: after `invalidate()`, it shows "Slice something first" and the mock got 0 requests
  - `sendTooBig`: with a stubbed `outG()` returning 3.6 MB of lines, it shows "This job is too big for the plotter's storage (3.6 MB of 3.5 MB). Lower the detail." and the mock got 0 requests
- [ ] **Step 2: Run** `node tests/test-send.js`. Expected: FAIL.
- [ ] **Step 3: Implement** `sendToPlotter` plus the Plot step's primary button "Send to plotter" with a live state line ("Uploading 42 %" via `XMLHttpRequest.upload.onprogress`, "Starting…", "Started on the plotter", or an error). Save .gcode and Copy G-code are secondary buttons.
- [ ] **Step 4: Run.** Expected: PASS, and all earlier test files still pass.
- [ ] **Step 5: Checkpoint** `t6.html`.

### Task 7: Final pass + deliverables

**Files:**
- Modify: `README.md` (Drawing workflow section: steps 1–4, Send to plotter, settings location)
- Regenerate: `pen-plotter.zip` (exclude `.build`, `tests/.tmp`, `app/.checkpoints`)

- [ ] **Step 1:** Run all of `node tests/test-export.js tests/test-shell.js tests/test-settings.js tests/test-send.js`. Expected: all PASS, zero page errors.
- [ ] **Step 2:** Pre-delivery checklist from UI UX Pro Max `references/pro-rules.md`, recorded as pass/fail in the final message. Take screenshots at 375/768/1024/1440 in both themes and remove one decorative element if anything competes with the sheet.
- [ ] **Step 3:** Update the README, rebuild the zip, and send it to the user.
