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
  // Which way round. The picture has Y 0 at its top edge, the machine at the front, where its Y switch is.
  // walk(): the moves as the machine makes them, from home (X-29 Y-6), with the pen's state
  const walk = lines => { let x = -29, y = -6, down = false; const r = []; lines.forEach((l, i) => {
    const p = /^M280 P0 S(\d+)/.exec(l); if (p) down = +p[1] === DN; if (!/^G[01] /.test(l)) return;
    const a = /X(-?[\d.]+)/.exec(l), b = /Y(-?[\d.]+)/.exec(l), m = { i, l, down, x0: x, y0: y, x: a ? +a[1] : x, y: b ? +b[1] : y }; x = m.x; y = m.y; r.push(m) }); return r };
  const run = J => page.evaluate(J => { __t.program(J); return __t.marlin(__t.G()) }, J);
  const mark = walk(await page.evaluate(() => { // a black bar 10..110 mm from the left and 5..25 mm below the top edge
    const c = document.createElement('canvas'), g = c.getContext('2d'); c.width = 840; c.height = 594; g.fillStyle = '#fff'; g.fillRect(0, 0, 840, 594); g.fillStyle = '#000'; g.fillRect(20, 10, 200, 40);
    __t.setPic(c); __t.setStyle('pixel', 1); __t.program(__t.gen()); return __t.marlin(__t.G()) })).filter(m => m.down);
  const mr = f => Math.round(Math.min(...mark.map(m => m[f]))) + '..' + Math.round(Math.max(...mark.map(m => m[f])));
  check('exportFlip: a mark near the top left of the picture comes out near Y 297, still on the left', mark.length > 5 && mark.every(m => m.y >= 265 && m.y <= 297 && m.x <= 120), 'X ' + mr('x') + ', Y ' + mr('y'));
  // the rack is in machine coordinates already: slot 1 (Y 81) nearest the front, each slide 15 mm to the front and back
  const line = [[[60, 100], [90, 100]]], four = await run([line, line, line, line]), fw = walk(four), rk = {};
  four.forEach((l, i) => { const m = /^; (pick|park) T(\d)/.exec(l); if (!m) return; const before = fw.filter(w => w.i < i).pop();
    rk[m[1] + m[2]] = [before.x + ',' + before.y].concat(fw.filter(w => w.i > i).slice(0, 5).filter(w => w.x === -23).map(w => w.y)).join(' ') });
  const want = { pick1: '8,81 81 66', pick2: '8,126 126 111', pick3: '8,171 171 156', pick4: '8,216 216 201', park1: '8,66 66 81', park2: '8,111 111 126', park3: '8,156 156 171', park4: '8,201 201 216' };
  check('exportFlip: picks and parks keep Y 81, 126, 171 and 216, and the lane leads straight to them', Object.keys(want).every(k => rk[k] === want[k]), JSON.stringify(rk));
  // the pick ends 15 mm nearer the front than it began, so a line that starts beside slot 1 needs its own move there
  const beside = walk(await run([[[[8, 216], [60, 216]]], [], [], []])).find(m => m.down);
  check('exportFlip: a line that starts beside the slot starts there, not where the pen came out', beside.x0 === 8 && beside.y0 === 81, beside.x0 + ',' + beside.y0);
  // homing ends at X -29 Y -6, left of the rack, so the first move must pass in front of it (its block spans Y 41..256)
  const first = four.findIndex(l => /^; pick/.test(l)), hits = fw.filter(m => m.i < first).filter(m => { for (let t = 0; t <= 1; t += .02) { const x = m.x0 + (m.x - m.x0) * t, y = m.y0 + (m.y - m.y0) * t; if (x < 0 && y > 41 && y < 256) return true } return false }), end = fw[fw.length - 1];
  check('exportFlip: from home to the first pen nothing sweeps across the rack', hits.length === 0, hits.map(m => m.l + ' from ' + m.x0 + ',' + m.y0).join(' / '));
  check('exportFlip: the job ends at the front left corner', end.x === 0 && end.y === 0, end.x + ',' + end.y);
  // paper: every size lies in the front left corner. Top edge and left edge of the picture, each from its top left corner
  const papers = [
    ['A3', [], 420, 297, '0,297 > 420,297', '0,297 > 0,0'],
    ['A4', ['A4'], 297, 210, '0,210 > 297,210', '0,210 > 0,0'],
    ['A5', ['A5'], 210, 148, '0,148 > 210,148', '0,148 > 0,0'],
    ['A6', ['A6'], 148, 105, '0,105 > 148,105', '0,105 > 0,0'],
    ['A4 portrait, turned clockwise (top edge to the right)', ['A4', 'Portrait', 'Turn clockwise'], 210, 297, '297,210 > 297,0', '297,210 > 0,210'],
    ['A4 portrait, turned counter-clockwise (top edge to the left)', ['A4', 'Portrait', 'Turn counter-clockwise'], 210, 297, '0,0 > 0,210', '0,0 > 297,0']];
  await page.evaluate(() => __t.go('image')); await page.waitForTimeout(200);
  for (const [name, taps, w, h, top, left] of papers) {
    for (const t of taps) { await page.click('#paperBox button:text-is("' + t + '")'); await page.waitForTimeout(80) }
    const e = walk(await run([[[[0, 0], [w, 0]], [[0, 0], [0, h]]], [], [], []])).filter(m => m.down).map(m => m.x0 + ',' + m.y0 + ' > ' + m.x + ',' + m.y);
    check('exportPaper: ' + name + ' lies in the front left corner, not mirrored', e[0] === top && e[1] === left, 'top edge ' + e[0] + ', left edge ' + e[1]);
  }
  // everything the app shows or saves counts Y the machine's way: a line along the picture's top edge is at Y 297, slot 1 at Y 81
  await page.click('#paperBox button:text-is("Landscape")'); await page.click('#paperBox button:text-is("A3")');
  const raw = await page.evaluate(() => { __t.program([[[[0, 0], [420, 0]]], [], [], []]); __t.MK.out = 0; const r = __t.outG(); __t.MK.out = 1; return r });
  check('exportPlain: the plain G-code (Export for Marlin off) is not mirrored either', raw.includes('G1 X420.0 Y297.0') && raw[raw.indexOf(raw.find(l => /^M6 T1/.test(l))) - 1] === 'G0 X8.0 Y81.0', raw.join(' | '));
  await page.evaluate(() => { __t.pause(); __t.go('preview') }); await page.waitForTimeout(500);
  const panel = await page.$$eval('#gcode .gl', rs => rs.filter(r => r.style.display !== 'none').map(r => r.querySelector('span').textContent));
  check('exportPanel: the G-code panel shows the same numbers', JSON.stringify(panel) === JSON.stringify(raw), panel.join(' | '));
  check('no page errors', errors.length === 0, errors.join('; '));
  // the list reuses its rows: wherever it is, each row shows its own line, and only the current one is marked
  const list = () => page.evaluate(() => { const g = document.querySelector('#gcode'), top = g.getBoundingClientRect(), all = __t.G();
    const rows = [...g.querySelectorAll('.gl')].filter(r => r.style.display !== 'none').map(r => { const b = r.getBoundingClientRect(); return { n: +r.querySelector('em').textContent, text: r.querySelector('span').textContent, y: b.top, seen: b.bottom > top.top && b.top < top.bottom, on: r.classList.contains('on') } }).sort((a, b) => a.y - b.y);
    const lines = rows.filter(r => r.seen); return { from: lines[0].n, many: lines.length, inOrder: rows.every((r, i) => !i || r.n === rows[i - 1].n + 1), right: rows.every(r => r.text.replace(/ Y\S+/, '') === all[r.n].replace(/ Y\S+/, '')), on: rows.filter(r => r.on).map(r => r.n) } });
  const still = async () => { let a = -1, l; for (let i = 0; i < 25; i++) { await page.waitForTimeout(120); l = await list(); if (l.from === a) return l; a = l.from } return l }; // it glides to its line
  await page.evaluate(() => { const pl = []; for (let i = 0; i < 300; i++) pl.push([20 + i, 20 + (i % 7)]); __t.program([[pl], [], [], []]); document.querySelector('.gsp').style.height = __t.G().length * 21 + 'px'; __t.go('preview') });
  const seen = [];
  for (const v of [0, 400, 401, 1000, 250]) { await page.$eval('#scrub', (r, v) => { r.value = v; r.dispatchEvent(new Event('input', { bubbles: true })) }, v); seen.push(await still()) }
  check('gcodeList: every row shows its own line, one is marked', seen.every(l => l.many > 5 && l.inOrder && l.right && l.on.length === 1) && new Set(seen.map(l => l.from)).size >= 4, JSON.stringify(seen));
  await page.$eval('#gcode', g => { g.dispatchEvent(new Event('wheel')); g.scrollTop = 0 });
  const topped = await still();
  check('gcodeList: scrolled to the top by hand it starts at line 0', topped.from === 0 && topped.inOrder && topped.right, JSON.stringify(topped));
  await page.evaluate(() => __t.program([[[[60, 100], [90, 100]]], [], [], []])); await page.$eval('#scrub', r => { r.value = 0; r.dispatchEvent(new Event('input', { bubbles: true })) });
  const fewer = await still();
  check('gcodeList: a shorter program leaves no old lines', fewer.right && fewer.inOrder && fewer.many < 25, JSON.stringify(fewer));
  await browser.close(); finish();
})();
