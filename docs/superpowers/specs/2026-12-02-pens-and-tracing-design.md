# Pens, colour mixing and cleaner tracing: design

## Why
The owner plots photos and drawings with real pens, pencils and crayons. Right now the app pretends every pen is a 0.45 mm
cyan/magenta/yellow/black fineliner. As a result:
- black areas come out as a cyan/magenta/yellow checkerboard (screwdriver handles),
- light grey parts turn into blocky staircase scraps (screwdriver shafts),
- line drawings get every line traced twice (CAD drawing).

The app should know what each pen really is (type, colour, width, strength), mix colours from the pens actually loaded,
show a preview that looks like those materials, and trace pictures cleanly.

## Goals
1. **Pen library.** Any number of pens. Each pen has a name, a colour (free choice), and a type preset. The preset fills in
   width, strength and texture. Width and strength can still be adjusted per pen.
2. **Type presets:**

   | Type | Width | Strength | Preview texture |
   |---|---|---|---|
   | Fineliner | 0.4 mm | 0.95 | solid |
   | Ballpoint | 0.5 mm | 0.75 | slight grain |
   | Marker | 1.0 mm | 0.85 | solid, see-through overlaps |
   | Pencil | 0.35 mm | 0.40 | fine grain |
   | Coloured pencil | 0.5 mm | 0.55 | fine grain |
   | Crayon | 1.2 mm | 0.65 | coarse, waxy gaps |

3. **Rack = 4 slots.** Each slot holds one pen from the library and can be switched off, like today.
   Default library and rack: 4 fineliners named Cyan, Magenta, Yellow, Black, so first-run output stays close to today.
4. **Colour mixing from the loaded pens.** For every target colour, work out how much of each loaded pen to lay down,
   given each pen's colour and strength. Dark areas use the black (darkest) pen, not stacked C+M+Y.
   A weak pen (pencil) cannot reach full darkness, and the solver must account for that.
5. **Width-aware hatching.** Line spacing = pen width ÷ coverage, so a crayon gets wider gaps than a fineliner.
   This applies to Pixel, Circles and colour Contour fills. Today 0.5 mm is hard-coded.
6. **Preview looks like the material.** Each stroke is drawn at the pen's real width, with opacity from its strength
   and a texture pattern from its type.
7. **Cleaner Contour:**
   - Region outlines are traced with sub-pixel marching squares on smoothed region masks, then smoothed and simplified.
     They no longer follow pixel edges, so there are no staircases.
   - Higher default detail. Thin features are not erased by the 3×3 clean-up.
   - **Edge lines** (on by default, toggle in Contour): low-contrast edges such as metal shafts are found on a fine
     grayscale grid (gradient, thin to 1 px, hysteresis), chained into smooth single lines and drawn with the darkest pen.
8. **Line art mode** (new style next to Contour/Pixel/Circles): dark strokes are thinned to their centre line
   (skeleton) and each one is drawn once. Meant for sketches and technical drawings.
9. Library, rack and settings survive a reload (localStorage).

## Non-goals
- More than 4 rack slots.
- Vector import (DXF/SVG).
- Physically exact ink simulation.

## Anti-goals (a failure even if it "works")
- Default output looks worse than today for a plain colour photo.
- Slicing at default detail takes noticeably longer than today (target ≤ about 3 s for A3 on a laptop).
- Firmware-facing G-code changes shape: pick/park moves, M280, bounds and the modal F all stay as they are.
- Any existing test breaks.

## Constraints
- Single offline HTML file, vanilla JS in the one IIFE. Grep every new name for clashes before adding it.
- TDD: every behaviour gets a failing test first (Node + Playwright, `__t` hook).
- Test pictures are drawn in the test on a canvas (dark rounded bars with light grey thin shafts, a CAD-like line
  drawing). The owner's photos are not committed (the product photo is not theirs to publish).

## Approaches considered
1. **Pen library + general colour mixing + new tracing.** *Picked by the owner.* Correct for any pen colours. Fixes
   black, silver and line drawings together.
2. Per-slot type/colour but keep CMYK separation. Quicker, but non-CMYK pens (red, brown) would mix wrongly.
3. Tracing fixes only. Smallest, but leaves the black bug and adds no pens.

## How it works (decided)
- **Runtime model:** `PENS` stays a 4-entry array (one per slot), rebuilt from the library + rack, now with
  `w` (width), `s` (strength) and `t` (type) on top of `c`, `n`, `a` (hatch angle per slot) and `on`.
  The rest of the app keeps using slot indices, so 3D, maps and shapes keep working.
- **Mixing:** use log-density (Beer–Lambert-style) per RGB channel. A pen's absorbance per channel is
  `−ln(1 − s·(1 − colour))`. Solve the coverage `a ∈ [0,1]` per pen by projected gradient descent, with a small
  penalty on total coverage so the cheapest single pen wins (black beats C+M+Y for dark). Results are cached per
  quantised colour.
- **Hatch:** spacing `w / a` (clamped); `hatch()` line count `≈ a·cell / w`; spiral pitch scaled by `w`.
- **Shapes (Design):** a shape's colour stays as 4 per-slot percentages. The slider labels show the slot pens' names
  instead of C/M/Y/K.
- **Where you edit:**
  - Style step → "Pens in the rack": each slot row has a pen picker (library dropdown) and the on/off toggle.
  - Settings → **Pens**: the library list with Add pen, and editing name, type, colour, width, strength, Delete.
    A pen that is loaded in the rack can't be deleted.

## Left to the builder
Exact UI markup and styling (match the existing tokens), noise-tile sizes, solver step count and penalty weight,
edge thresholds, the default Contour detail value, and the cache size.

## Acceptance checks
- A synthetic black handle sliced in colour Contour or Pixel is drawn mostly (≥ 80% of ink length) with the Black pen.
- A synthetic light grey shaft on white produces at least one long continuous line along it, with no staircase
  (segments not limited to the grid axes).
- Line art on a synthetic single-line drawing gives no doubled lines (no two parallel strokes within 1 mm).
- Changing a slot's pen type changes hatch spacing and the preview stroke width.
- Library and rack survive a reload; custom pens can be added, edited and deleted.
- All existing tests still pass; the export stays within the bed and keeps the modal F.
