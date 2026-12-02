# Pens, colour mixing and cleaner tracing: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Pen library with type presets and free colours; colours mixed from the loaded pens; width-aware hatching;
material-looking preview; smooth Contour outlines plus edge lines; a Line art mode.

**Architecture:** Everything stays inside `app/Drawing-Robot.html` (one IIFE). `PENS` stays a 4-slot runtime array and is
rebuilt from a persisted library (`LIB`) and rack (`RACK`), so the 3D, map and shape code keeps using slot indices.
New pure functions (`mixFor`, `traceMask`, `edgeLines`, `lineArt`) are exposed to the tests through the harness hook.

**Tech Stack:** Vanilla JS, Canvas 2D, Node + Playwright tests.

**Spec:** `docs/superpowers/specs/2026-12-02-pens-and-tracing-design.md`

## Global Constraints
- Single offline HTML file. Grep each new top-level name for clashes (`mk` and `view` clashed before).
- All existing tests keep passing. The one intended edit: the `test-settings.js` section list gains `Pens` after `Pen rack`.
- G-code shape is unchanged: pick/park moves, M280, bounds X −35..425 / Y −5..300, modal F.
- Presets: Fineliner 0.4/0.95 solid · Ballpoint 0.5/0.75 grain · Marker 1.0/0.85 solid · Pencil 0.35/0.40 grain ·
  Coloured pencil 0.5/0.55 grain · Crayon 1.2/0.65 wax (width mm / strength).
- Default library = 4 fineliners Cyan `#12a8c9`, Magenta `#d6338a`, Yellow `#f2c318`, Black `#26262b`, loaded T1..T4.
- Test pictures are drawn on canvases inside the tests. No owner photos are committed.

## Review Focus
- Old localStorage with no `pens` key → the defaults load and nothing throws. *(Task 1 test)*
- A rack with only light pens (for example all pencils) on a black area → coverage capped, slicing still finishes. *(Task 2 test)*
- The user deletes the last library pen not in the rack, or tries to delete a loaded pen → refused with a toast. *(Task 5 test)*
- A huge Detail value with edge lines on → slicing still finishes in a reasonable time (≤ 8 s in the test browser). *(Task 7 test)*
- Line art on a photo (not line work) → still finishes, with no page errors. *(Task 8 test)*

---

### Task 1: Pen model, library and persistence
**Files:** Modify `app/Drawing-Robot.html` (PENS definition ~l.342, plist ~l.612). Test: create `tests/test-pens.js`; add
hook names to `tests/harness.js`.

**Interfaces:**
- Produces:
  - `PTYPES` — the preset map `{fine,ball,marker,pencil,cpencil,crayon}`, each `{n,w,s,tex}`.
  - `LIB` — array of `{id,n,t,c,w,s}`.
  - `RACK` — `[id×4]`.
  - `ON` — `[0|1 ×4]`.
  - `penSync()` — rebuilds `PENS[i]={c,n,a,on,ox,oy,w,s,t}` from LIB+RACK+ON. Keeps the per-slot `a/ox/oy` defaults.
  - `penSave()` — writes localStorage key `"pens"`.
  - Hook names: `PENS:function(){return PENS}`, `LIB:function(){return LIB}`, `RACK:function(){return RACK}`,
    `PTYPES`, `penSync`, `penSave`.
- [ ] Test `pensDefault`: after `localStorage.clear()` + reload → 4 PENS, names `Cyan, Magenta, Yellow, Black`, every
  `w===0.4`, `s===0.95`, `t==="fine"`.
- [ ] Test `pensPersist`: push a pen `{id:"x",n:"Red crayon",t:"crayon",c:"#d22",w:1.2,s:.65}`, set `RACK[1]="x"`,
  `penSave()`, reload → `PENS[1].n==="Red crayon"` and `PENS[1].w===1.2`.
- [ ] Test `pensBadStorage`: `localStorage.pens="{bad"` + reload → defaults and no page errors.
- [ ] Run (FAIL), implement, run (PASS), commit.

### Task 2: Colour mixing from the loaded pens
**Files:** Modify the app (`cmyk` callers in `gen` and `ccontour`). Test: `tests/test-pens.js`.

**Interfaces:**
- Consumes: `PENS[i].c/.s/.on`.
- Produces: `mixFor(r,g,b) -> [a0,a1,a2,a3]`, each coverage in 0..1 per slot (0 if the slot is off). Hook `mixFor`.
- [ ] Test `mixBlack`: `mixFor(20,20,20)` → `a[3] >= .8` and `a[0]+a[1]+a[2] < a[3]`.
- [ ] Test `mixYellow`: `mixFor(242,195,24)` → `a[2] > .7`, the others `< .15`.
- [ ] Test `mixWhite`: `mixFor(255,255,255)` → all `< .03`.
- [ ] Test `mixWeak`: all 4 slots set to Pencil Black (s .4) → `mixFor(0,0,0)` every value ≤ 1 and finite.
- [ ] Implementation:
  - Density `D_c=-ln(max(.02,t_c))`; pen absorbance `A_pc=-ln(max(.02,1-s_p(1-col_pc)))`.
  - Minimise `Σ_c(Σ_p a_p A_pc − D_c)² + λΣa_p` with λ=.02, using 60 projected-gradient steps clamped to [0,1].
  - Cache by `(r>>3,g>>3,b>>3)`; clear the cache in `penSync`.
- [ ] Replace `cmyk(...)` in `gen` (pixel/circles) and in `ccontour` (`V=`) with `mixFor`. Keep the existing exponent
  shaping: `Math.pow(v,mode==="pixel"?2:1.4)` becomes linear coverage times `INK`, because coverage is already physical.
- [ ] Tests run, then `node tests/test-export.js` must still pass (size < 90% of baseline). Commit.

### Task 3: Width-aware hatching
**Files:** the app's `hatch`, `fill`, `spiral`. Test: `tests/test-pens.js`.
- [ ] Test `hatchWidth`: hook `hatch` → `hatch(0,0,4,0,.5)` with `PENS` width context. Signature becomes
  `hatch(cx,cy,cs,ang,a,w)`. Line count with w=1.2 < line count with w=.4.
- [ ] Changes:
  - `hatch`: `n=max(1,round(a*cs/w))`.
  - `fill`: `s=max(w*.9,min(w*6,w/a))`.
  - `spiral(cx,cy,cs,a,w)`: pitch `pc=w*.95`.
  - All callers pass `PENS[p].w`.
- [ ] Run all tests, commit.

### Task 4: Preview looks like the material
**Files:** the app's `stroke()` (~l.536). Test: `tests/test-pens.js`.
- **Produces:** `penLook(i) -> {lw, alpha, tex}`.
  - `lw` = width mm (minimum 0.9 px on screen).
  - `alpha`: strength × 0.95, but 0.8 for a marker.
  - `tex`: `"solid"|"grain"|"wax"`.
  - `texPat(i, ctx)` gives a cached `CanvasPattern` (noise tile tinted with the pen colour; grain 2 px dots ~35% gaps,
    wax 4 px blobs ~45% gaps). Hook `penLook`.
- [ ] Test `lookPencil`: set slot 3 to Pencil → `penLook(3)` gives `{tex:"grain"}`, `alpha<.5`, `lw===.35`.
- [ ] `stroke()` uses `penLook` (width `lw*sc`, alpha, pattern as strokeStyle when `tex!=="solid"`).
- [ ] Test `previewRenders`: slice with a Crayon slot, go to preview, no page errors. Commit.

### Task 5: Pen editing UI
**Files:** the app's `plist()` (Style) and `setUI()` (new section `Pens` after `Pen rack`). Tests: `tests/test-pens.js`,
edit `tests/test-settings.js` (section list).
- **Style:** each `.prow` gets a `<select aria-label="Pen in slot N">` listing the library. Change → `RACK[i]=id`,
  `penSync()`, `penSave()`, `plist()`, `pens()`, toast "Rack updated. Slice again".
- **Settings → Pens:**
  - Each library pen is a row (`.lpen`) with: name `<input aria-label="Pen name">`, type `<select aria-label="Pen type">`,
    `<input type=color aria-label="Pen colour">`, width and strength steppers, and a Delete button.
  - Picking a type sets `w` and `s` from `PTYPES`.
  - Last row: an "Add pen" button that adds `{n:"New pen",t:"fine",c:"#26262b"}`.
  - Delete of a pen whose id is in `RACK` → toast "Unload it from the rack first", and nothing is deleted.
- [ ] Tests:
  - `uiAddPen`: Add pen increases `LIB.length` by 1.
  - `uiType`: set the type to Crayon → that pen's `w===1.2`, `s===.65`.
  - `uiColour`: set the colour input to `#ff0000` → the pen's `c==="#ff0000"`.
  - `uiAssign`: the select in slot 2 picks the new pen → `RACK[1]` equals its id.
  - `uiDeleteLoaded`: deleting it is refused.
  - `uiPersist`: the changes survive a reload.
- [ ] The shape colour sliders' labels use `PENS[i].n.charAt(0)` instead of C/M/Y/K. Commit.

### Task 6: Smooth Contour outlines
**Files:** the app's `regions`, `ccontour`, `contour`. Test: create `tests/test-trace.js`.
- **Hook:** `setPic:function(c){SRC[3]={n:"Test",c:c};img=3}`, `setStyle:function(m,c){mode=m;col=c}`, `gen`.
- **Produces:** `traceMask(mask,nx,ny,cw,ch) -> polylines` in mm: marching squares at 0.5 on a 3×3-blurred mask,
  2 Chaikin passes, Douglas–Peucker 0.15 mm. `smoothLine(pl)` is shared by later tasks.
- **Changes:**
  - `ccontour` outlines: for each region k, build the mask `lab==k` and trace it; drop loops under 1 mm.
  - `regions`: the clean-up only replaces a pixel when it differs from all 8 neighbours.
  - Default `det.cc` goes 90 → 160 and `DET.cc` max 200 → 320.
  - Mono `contour` lines are passed through `smoothLine`.
- [ ] Tests:
  - `traceSmooth`: a dark ellipse rotated 30° on white, colour Contour → in the outline pen's polylines, under 35% of
    segments are axis-aligned (|dx|<.01 or |dy|<.01).
  - `traceThin`: a dark 3 px line across the picture survives (some polyline longer than 100 mm).
- [ ] Commit.

### Task 7: Edge lines
**Files:** the app (Contour options plus a new function). Test: `tests/test-trace.js`.
- **Produces:**
  - `edgeLines(nx) -> polylines` in mm. Work on a grayscale grid nx = `det` × 2 capped at 900:
    Sobel → non-max suppression → hysteresis (high = 0.12, low = 0.05 of the max-normalised gradient) → chain the
    8-connected edge pixels → `smoothLine`.
  - Drop lines under 2 mm, and drop lines that lie within 0.6 mm of a region outline already drawn (avoids doubling).
  - Toggle `#tEdge` "Edge lines On/Off" (shown in Contour); `EDG=1` default.
  - The edge lines go to the darkest loaded pen.
- [ ] Tests:
  - `edgeShaft`: light grey `#c8c8c8` 6 px bar at 20° on white, colour Contour → some polyline ≥ 60% of the bar length
    with its direction within 5° of 20°.
  - `edgeSpeed`: Detail at max with edges on → `gen()` takes under 8 s.
- [ ] Commit.

### Task 8: Line art mode
**Files:** the app (mode button `data-m="line"`, `DET.line=[100,600]`, `det.line=300`). Test: `tests/test-trace.js`.
- **Produces:** `lineArt(n) -> polylines`.
  1. Grayscale on an n-wide grid; threshold at Otsu, dark = ink.
  2. Zhang–Suen thinning.
  3. Chain the skeleton pixels (break at junctions, then join through junctions when the directions continue).
  4. Drop spurs under 1.5 mm, then `smoothLine`.
  5. Everything goes to the selected single pen (`bpen()`); the Color/Single toggle is hidden in this mode.
- [ ] Tests:
  - `lineSingle`: 3 px black circle r=80 px plus a line on white → total drawn length within ±15% of the true length
    (not doubled).
  - `lineNoDouble`: sample 200 points on the strokes; under 5% have another stroke parallel within 0.3–1.0 mm.
  - `linePhoto`: line art on the "Sunset" picture finishes with no page errors.
- [ ] Commit.

### Task 9: Docs and delivery
- [ ] README "Drawing workflow" and CLAUDE.md:
  - pens (library, types, rack),
  - mixing,
  - edge lines,
  - Line art,
  - the new test file names and the new totals.
- [ ] Run every test file and confirm all pass. Commit, then push.
- [ ] Copy `app/Drawing-Robot.html` to the user (SendUserFile).
