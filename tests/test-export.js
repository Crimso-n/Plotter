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
  check('exportCompact: X within -35..425', Math.min(...xs) >= -35 && Math.max(...xs) <= 425, Math.min(...xs) + '..' + Math.max(...xs));
  check('exportCompact: Y within -5..300', Math.min(...ys) >= -5 && Math.max(...ys) <= 300, Math.min(...ys) + '..' + Math.max(...ys));
  // Marlin runs M280 as soon as it reads it, so the queued moves must finish first (M400),
  // and the servo is switched off after it arrives (S-1) so it doesn't jitter while the motors run
  let bad = [];
  out.forEach((l, i) => { if (/^M280 P0 S\d/.test(l) && !(out[i - 1] === 'M400' && /^G4 P\d+/.test(out[i + 1]) && /^M280 P0 S-1/.test(out[i + 2]))) bad.push(i + ': ' + out.slice(i - 1, i + 3).join(' | ')) });
  check('exportServo: every pen move waits for the motors, then switches the servo off', bad.length === 0 && out.some(l => /^M280 P0 S\d/.test(l)), bad.slice(0, 2).join(' / '));
  const size = out.join('\n').length;
  check('exportCompact: < 90% of baseline size', size < BASELINE * 0.9, size + ' bytes vs ' + Math.round(BASELINE * 0.9));
  check('no page errors', errors.length === 0, errors.join('; '));
  await browser.close(); finish();
})();
