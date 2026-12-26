const { openApp, check, finish } = require('./harness');
const BASELINE = 2114612; // bytes, Marlin export of the default "Sunset" pixel slice before compaction
(async () => {
  const { browser, page, errors } = await openApp();
  const out = await page.evaluate(() => __t.marlin(__t.G())), DN = await page.evaluate(() => __t.MK.dn);
  // modal feedrate: a motion line never repeats the F already in effect
  let lastF = null, repeats = 0, g0Down = 0, pen = null, xs = [], ys = [];
  for (const l of out) {
    if (/^G28|^; (pick|park)/.test(l)) lastF = null;
    if (/^M280 P0 S\d/.test(l)) pen = +/S(\d+)/.exec(l)[1] === DN ? 'down' : 'up';
    if (!/^G[01] /.test(l)) continue;
    const f = (/ F(\d+)/.exec(l) || [])[1];
    if (f) { if (f === lastF) repeats++; lastF = f; }
    if (l.startsWith('G0') && pen !== 'up') g0Down++;
    const x = /X(-?[\d.]+)/.exec(l), y = /Y(-?[\d.]+)/.exec(l);
    if (x) xs.push(+x[1]); if (y) ys.push(+y[1]);
  }
  check('exportCompact: modal feedrate (no repeated F)', repeats === 0, repeats + ' repeated F values');
  check('exportCompact: pen up before every G0', g0Down === 0, g0Down + ' G0 with pen down');
  check('exportCompact: X within -29..427', Math.min(...xs) >= -29 && Math.max(...xs) <= 427, Math.min(...xs) + '..' + Math.max(...xs));
  check('exportCompact: Y within -6..303', Math.min(...ys) >= -6 && Math.max(...ys) <= 303, Math.min(...ys) + '..' + Math.max(...ys));
  // Marlin runs M280 as soon as it reads it, so the queued moves must finish first (M400),
  // and the servo is switched off after it arrives (S-1) so it doesn't jitter while the motors run
  let bad = [];
  out.forEach((l, i) => { if (/^M280 P0 S\d/.test(l) && !(out[i - 1] === 'M400' && /^G4 P\d+/.test(out[i + 1]) && /^M280 P0 S-1/.test(out[i + 2]))) bad.push(i + ': ' + out.slice(i - 1, i + 3).join(' | ')) });
  check('exportServo: every pen move waits for the motors, then switches the servo off', bad.length === 0 && out.some(l => /^M280 P0 S\d/.test(l)), bad.slice(0, 2).join(' / '));
  // homing X first would run the pen lift through the standing pens when it starts level with the rack
  check('exportHome: homes Y first, then X', out.filter(l => /^G28/.test(l)).map(l => l.split(' ;')[0]).join(' , ') === 'G28 Y , G28 X', out.filter(l => /^G28/.test(l)).join(' , '));
  const size = out.join('\n').length;
  check('exportCompact: < 90% of baseline size', size < BASELINE * 0.9, size + ' bytes vs ' + Math.round(BASELINE * 0.9));
  // pen swaps: the lift hits pens standing in the rack if Y changes while X < 8,
  // except the short slide along a slot's L (at the slot's own X)
  const sw = await page.evaluate(() => __t.marlin(['G21', 'G0 X200 Y20', 'M6 T1', 'G1 X200 Y250', 'M6 T0', 'M6 T4', 'G0 X300 Y100', 'M6 T0', 'M30']));
  // (the full export is checked only for X < 0, the rack's side of the sheet edge)
  const laneBad = (lines, edge = 8) => { let cx = null, cy = null, badY = [];
  for (const l of lines) { if (/^G28/.test(l)) { cx = cy = null; continue } if (!/^G[01] /.test(l)) continue; const x = /X(-?[\d.]+)/.exec(l), y = /Y(-?[\d.]+)/.exec(l);
    const nx = x ? +x[1] : cx, ny = y ? +y[1] : cy;
    if (cx !== null && ny !== cy && (cx < edge || nx < edge) && !(cx === nx && Math.abs(ny - cy) <= 20)) badY.push(l + ' from ' + cx + ',' + cy);
    cx = nx; cy = ny; } return badY };
  const b1 = laneBad(sw), b2 = laneBad(out, 0), nsw = out.filter(l => /^; pick/.test(l)).length;
  check('exportSwap: front-to-back moves stay at X >= 8 near the rack', b1.length === 0 && b2.length === 0 && nsw > 1, nsw + ' picks; ' + b1.concat(b2).slice(0, 3).join(' / '));
  const sy = []; let py = null;
  for (const l of sw) { const y = /^G[01] .*Y(-?[\d.]+)/.exec(l); if (y) py = +y[1]; if (/^G1 X-23\.0/.test(l)) sy.push(py); }
  check('exportSwap: slots 1 and 4 at Y 81 and 216 (45 mm apart)', sy.includes(81) && sy.includes(216), sy.join(','));
  // the rack's L runs toward the front (-Y), away from the servo, so each slide lowers Y by 15
  const sl = []; let lx = null, ly = null;
  for (const l of sw) { const x = /^G1 .*X(-?[\d.]+)/.exec(l), y = /^G1 Y(-?[\d.]+)/.exec(l); if (y && lx === -23) sl.push(+y[1] - ly); if (/^G[01] /.test(l)) { const a = /X(-?[\d.]+)/.exec(l), b = /Y(-?[\d.]+)/.exec(l); if (a) lx = +a[1]; if (b) ly = +b[1]; } }
  check('exportSwap: the L slide goes 15 mm toward the front', sl.length >= 4 && sl.every(d => Math.abs(d) === 15) && sl.filter((d, i) => i % 2 === 0).length > 0, sl.join(','));
  const pk = sw.slice(sw.findIndex(l => /^; pick/.test(l))), ys0 = [];
  { let cy = null, cx = null; for (const l of pk) { if (/^; (park|pick)/.test(l) && ys0.length) break; const a = /X(-?[\d.]+)/.exec(l), b = /Y(-?[\d.]+)/.exec(l); if (a) cx = +a[1]; if (b) cy = +b[1]; if (/^G1 /.test(l) && cx === -23) ys0.push(cy); } }
  check('exportSwap: pick ends the slide in front of the slot (lower Y)', ys0.length >= 2 && ys0[ys0.length - 1] < ys0[0], ys0.join(','));
  check('no page errors', errors.length === 0, errors.join('; '));
  await browser.close(); finish();
})();
