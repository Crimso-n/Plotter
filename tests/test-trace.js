const { openApp, check, finish } = require('./harness');
// Pictures are drawn here on a canvas (960 x 679, A3 shape) and handed to the app as "Your image".
const PICS = {
  ellipse: g => { g.fillStyle = '#fff'; g.fillRect(0, 0, 960, 679); g.save(); g.translate(480, 340); g.rotate(Math.PI / 6); g.fillStyle = '#111'; g.beginPath(); g.ellipse(0, 0, 300, 140, 0, 0, 7); g.fill(); g.restore() },
  thin: g => { g.fillStyle = '#fff'; g.fillRect(0, 0, 960, 679); g.strokeStyle = '#111'; g.lineWidth = 3; g.beginPath(); g.moveTo(80, 600); g.lineTo(880, 120); g.stroke() },
  shaft: g => { let bg = g.createLinearGradient(0, 0, 960, 0); bg.addColorStop(0, '#ffffff'); bg.addColorStop(1, '#e6e6e6'); g.fillStyle = bg; g.fillRect(0, 0, 960, 679);
    g.fillStyle = '#18181a'; g.fillRect(700, 60, 220, 130); g.fillStyle = '#f2c318'; g.fillRect(640, 80, 60, 90);
    g.save(); g.translate(120, 560); g.rotate(-20 * Math.PI / 180); const sg = g.createLinearGradient(0, 0, 700, 0); sg.addColorStop(0, '#d2d2d2'); sg.addColorStop(.5, '#a8a8a8'); sg.addColorStop(1, '#c4c4c4');
    g.fillStyle = sg; g.fillRect(0, -5, 700, 10); g.fillStyle = 'rgba(255,255,255,.8)'; g.fillRect(0, -1, 700, 1.5); g.restore() },
  drawing: g => { g.fillStyle = '#fff'; g.fillRect(0, 0, 960, 679); g.strokeStyle = '#111'; g.lineWidth = 3; g.beginPath(); g.arc(300, 330, 80, 0, 7); g.stroke(); g.beginPath(); g.moveTo(450, 150); g.lineTo(850, 550); g.stroke() },
  faint: g => { g.fillStyle = '#fff'; g.fillRect(0, 0, 960, 679); g.strokeStyle = '#111'; g.lineWidth = 3; g.strokeRect(100, 100, 300, 300); g.strokeStyle = '#777'; g.lineWidth = 1; g.beginPath(); g.moveTo(500, 150); g.lineTo(900, 150); g.stroke() },
  dims: g => { g.fillStyle = '#fff'; g.fillRect(0, 0, 960, 679); g.strokeStyle = '#111'; g.lineWidth = 2; g.strokeRect(100, 100, 300, 250); g.fillStyle = '#111'; g.font = '13px sans-serif'; g.textBaseline = 'top'; g.fillText('10.2  45  R8', 520, 400) },
  dot: g => { g.fillStyle = '#efefe9'; g.fillRect(0, 0, 960, 679); g.fillStyle = '#3a3a3a'; g.font = '18px sans-serif'; g.textBaseline = 'top'; g.fillText('10.2', 520, 400) },
  grain: g => { g.fillStyle = '#efefe9'; g.fillRect(0, 0, 960, 679); g.strokeStyle = '#3a3a3a'; g.lineWidth = 2; g.strokeRect(100, 100, 300, 250); g.fillStyle = '#3a3a3a'; g.font = '18px sans-serif'; g.textBaseline = 'top'; g.fillText('45', 520, 400);
    const id = g.getImageData(0, 0, 960, 679); let sd = 5; for (let i = 0; i < id.data.length; i += 4) { sd = (sd * 16807) % 2147483647; const n = (sd / 2147483647 - .5) * 28; id.data[i] += n; id.data[i + 1] += n; id.data[i + 2] += n } g.putImageData(id, 0, 0) },
  notes: g => { const T = ['Toplotno sevanje je', 'valovanje, ki ga oddaja', 'vsako telo 0<a<1', 'E = A . T^4 [W]'];
    g.fillStyle = '#3a2418'; g.fillRect(0, 0, 960, 679); const pg = g.createLinearGradient(0, 40, 0, 640); pg.addColorStop(0, '#ece2ee'); pg.addColorStop(1, '#c9bccb'); g.fillStyle = pg; g.fillRect(90, 30, 780, 620);
    g.strokeStyle = '#a9b6d6'; g.lineWidth = 1.5; for (let y = 90; y < 640; y += 34) { g.beginPath(); g.moveTo(90, y); g.lineTo(870, y + 3); g.stroke() }
    g.strokeStyle = '#d99'; g.beginPath(); g.moveTo(170, 30); g.lineTo(170, 650); g.stroke();
    g.fillStyle = '#222'; [150, 340, 530].forEach(y => { g.beginPath(); g.arc(100, y, 12, 0, 7); g.fill() });
    g.fillStyle = '#26262e'; g.font = 'italic 22px serif'; T.forEach((t, i) => g.fillText(t, 200, 120 + i * 102));
    const id = g.getImageData(0, 0, 960, 679); let sd = 9; for (let i = 0; i < id.data.length; i += 4) { sd = (sd * 16807) % 2147483647; const n = (sd / 2147483647 - .5) * 20; id.data[i] += n; id.data[i + 1] += n; id.data[i + 2] += n } g.putImageData(id, 0, 0) },
  notesClean: g => { const T = ['Toplotno sevanje je', 'valovanje, ki ga oddaja', 'vsako telo 0<a<1', 'E = A . T^4 [W]'];
    g.fillStyle = '#fff'; g.fillRect(0, 0, 960, 679); g.fillStyle = '#26262e'; g.font = 'italic 22px serif'; T.forEach((t, i) => g.fillText(t, 200, 120 + i * 102)) },
  corners: g => { g.fillStyle = '#fff'; g.fillRect(0, 0, 960, 679); g.strokeStyle = '#111'; g.lineWidth = 3; g.lineJoin = 'miter'; g.strokeRect(200, 150, 400, 300); g.beginPath(); g.moveTo(650, 450); g.lineTo(650, 200); g.lineTo(880, 200); g.stroke(); g.beginPath(); g.arc(780, 360, 60, 0, 7); g.stroke() },
  dimText: g => { g.fillStyle = '#fff'; g.fillRect(0, 0, 960, 679); g.filter = 'blur(0.5px)'; g.translate(400, 300); g.rotate(-68 * Math.PI / 180); g.fillStyle = g.strokeStyle = '#222'; g.font = '13px sans-serif'; g.textBaseline = 'middle';
    const w = g.measureText('41,37').width; g.fillText('41,37', -w / 2, 0); g.lineWidth = 1.2; g.beginPath(); g.moveTo(-240, 0); g.lineTo(-w / 2 + 3, 0); g.moveTo(w / 2 - 1, 0); g.lineTo(240, 0); g.stroke() },
  dimTextAlone: g => { g.fillStyle = '#fff'; g.fillRect(0, 0, 960, 679); g.filter = 'blur(0.5px)'; g.translate(400, 300); g.rotate(-68 * Math.PI / 180); g.fillStyle = '#222'; g.font = '13px sans-serif'; g.textBaseline = 'middle'; const w = g.measureText('41,37').width; g.fillText('41,37', -w / 2, 0) },
  blueprint: g => { g.fillStyle = '#23408e'; g.fillRect(0, 0, 960, 679); g.strokeStyle = '#fff'; g.lineWidth = 3; g.beginPath(); g.arc(300, 330, 80, 0, 7); g.stroke(); g.beginPath(); g.moveTo(450, 150); g.lineTo(850, 550); g.stroke() },
};
async function slice(page, pic, mode, col, det) {
  return page.evaluate(([src, mode, col, det]) => {
    const c = document.createElement('canvas'); c.width = 960; c.height = 679; const g = c.getContext('2d'); (0, eval)('(' + src + ')')(g);
    __t.setPic(c); __t.setStyle(mode, col); if (det) Object.assign(__t.det(), det);
    const t0 = performance.now(), J = __t.gen(); return { J: J.map(a => a), ms: performance.now() - t0 };
  }, [PICS[pic].toString(), mode, col, det]);
}
const len = pl => { let s = 0; for (let i = 1; i < pl.length; i++) s += Math.hypot(pl[i][0] - pl[i - 1][0], pl[i][1] - pl[i - 1][1]); return s };
const outlines = J => J.flat().filter(pl => pl.length > 2);
(async () => {
  const { browser, page, errors } = await openApp({ width: 1440, height: 900 });
  // Task 6: smooth outlines
  let r = await slice(page, 'ellipse', 'contour', 1);
  let segs = 0, axis = 0;
  outlines(r.J).forEach(pl => { for (let i = 1; i < pl.length; i++) { const dx = Math.abs(pl[i][0] - pl[i - 1][0]), dy = Math.abs(pl[i][1] - pl[i - 1][1]); if (dx + dy < 1e-6) continue; segs++; if (dx < .01 || dy < .01) axis++ } });
  check('traceSmooth: a rotated ellipse outline is not a staircase', segs > 20 && axis / segs < .35, axis + ' axis-aligned of ' + segs);
  r = await slice(page, 'thin', 'contour', 1);
  const longest = Math.max(0, ...outlines(r.J).map(len));
  check('traceThin: a thin dark line survives', longest > 100, 'longest ' + Math.round(longest) + ' mm');
  // Task 7: edge lines (low-contrast edges such as a metal shaft become clean single lines)
  r = await slice(page, 'shaft', 'contour', 1);
  const S = 420 / 960, ang = -20 * Math.PI / 180, ux = Math.cos(ang), uy = Math.sin(ang), x0 = 120 * S, y0 = 560 * S, L = 700 * S;
  let best = 0;
  r.J.flat().filter(pl => pl.length > 2).forEach(pl => { const ts = [], off = pl.map(p => { const dx = p[0] - x0, dy = p[1] - y0, t = dx * ux + dy * uy; ts.push(t); return Math.abs(-dx * uy + dy * ux) });
    if (off.filter(o => o < 4).length / off.length < .9) return; best = Math.max(best, (Math.min(L, Math.max(...ts)) - Math.max(0, Math.min(...ts))) / L) });
  check('edgeShaft: a grey shaft gets one long clean line along it', best >= .6, 'best single line covers ' + Math.round(best * 100) + '% of the shaft');
  r = await slice(page, 'shaft', 'contour', 1, { cc: 320 });
  check('edgeSpeed: maximum detail still slices in under 8 s', r.ms < 8000, Math.round(r.ms) + ' ms');
  await page.evaluate(() => Object.assign(__t.det(), { cc: 160 }));
  // Task 8: Line art draws each line once, along its centre
  r = await slice(page, 'drawing', 'line', 0);
  const lines = r.J.flat(), total = lines.reduce((a, pl) => a + len(pl), 0), truth = (2 * Math.PI * 80 + 400 * Math.SQRT2) * 420 / 960;
  check('lineSingle: total length matches the drawing (not doubled)', Math.abs(total - truth) / truth < .15, Math.round(total) + ' mm vs ' + Math.round(truth) + ' mm');
  const smp = []; lines.forEach((pl, li) => { let acc = 0; for (let i = 1; i < pl.length; i++) { const d = Math.hypot(pl[i][0] - pl[i - 1][0], pl[i][1] - pl[i - 1][1]); for (let t = 0; t < d; t += 2) smp.push([pl[i - 1][0] + (pl[i][0] - pl[i - 1][0]) * t / d, pl[i - 1][1] + (pl[i][1] - pl[i - 1][1]) * t / d, li, acc + t]); acc += d } });
  const dbl = smp.filter(a => smp.some(b => { const d = Math.hypot(a[0] - b[0], a[1] - b[1]); return d > .3 && d < 1 && (a[2] !== b[2] || Math.abs(a[3] - b[3]) > 5) })).length;
  check('lineNoDouble: no parallel twin strokes', smp.length > 50 && dbl / smp.length < .05, dbl + ' of ' + smp.length + ' samples have a twin');
  r = await slice(page, 'faint', 'line', 0);
  const fl = r.J.flat().filter(pl => pl.every(p => Math.abs(p[1] - 150 * 420 / 960) < 2)).reduce((a, pl) => a + len(pl), 0);
  check('lineFaint: thin grey dimension lines are kept', fl > 400 * 420 / 960 * .8, Math.round(fl) + ' mm of ' + Math.round(400 * 420 / 960));
  r = await slice(page, 'blueprint', 'line', 0);
  const bt = r.J.flat().reduce((a, pl) => a + len(pl), 0);
  check('lineLight: light lines on a dark background (blueprint) are traced, not the background', Math.abs(bt - truth) / truth < .15, Math.round(bt) + ' mm vs ' + Math.round(truth) + ' mm');
  // Text: small numbers survive at low detail (traced at a finer grid where text is found)
  const inText = pl => pl.every(p => p[0] > 515 * 420 / 960 && p[0] < 640 * 420 / 960 && p[1] > 395 * 420 / 960 && p[1] < 420 * 420 / 960);
  const tlen = J => J.flat().filter(inText).reduce((a, pl) => a + len(pl), 0);
  const hiT = await slice(page, 'dims', 'line', 0, { line: 1200 }), loT = await slice(page, 'dims', 'line', 0, { line: 300 });
  const tl = tlen(loT.J), th = tlen(hiT.J), nt = loT.J.flat().filter(inText).length;
  check('lineText: small numbers are traced at low detail', th > 20 && tl > th * .6 && nt >= 6, Math.round(tl) + ' mm at detail 300 vs ' + Math.round(th) + ' mm at 1200, ' + nt + ' strokes');
  const box = loT.J.flat().filter(pl => !inText(pl)).reduce((a, pl) => a + len(pl), 0), boxT = 2 * (300 + 250) * 420 / 960;
  check('lineTextBox: the drawing around the text is unchanged', Math.abs(box - boxT) / boxT < .15, Math.round(box) + ' mm vs ' + Math.round(boxT));
  check('lineTextSpeed: Line art with text slices in under 4 s', loT.ms < 4000 && hiT.ms < 6000, Math.round(loT.ms) + ' / ' + Math.round(hiT.ms) + ' ms');
  await page.evaluate(() => Object.assign(__t.det(), { line: 700 }));
  r = await slice(page, 'dot', 'line', 0);
  const dots = r.J.flat().filter(inText).filter(pl => { const xs = pl.map(p => p[0]), ys = pl.map(p => p[1]); return Math.max(...xs) - Math.min(...xs) < 1 && Math.max(...ys) - Math.min(...ys) < 1 });
  check('lineTextDot: the decimal point in 10.2 is drawn', dots.length >= 1, r.J.flat().filter(inText).length + ' strokes, ' + dots.length + ' dots');
  r = await slice(page, 'grain', 'line', 0);
  const gl = r.J.flat(), specks = gl.filter(pl => len(pl) < 1.5 && !inText(pl)).length;
  check('lineTextGrain: grainy paper (a phone photo) does not turn into specks', specks < 10 && gl.filter(inText).length >= 2, specks + ' specks, ' + gl.filter(inText).length + ' strokes in the text');
  // Text that a dimension line runs into is still traced as text
  const inDim = pl => pl.every(p => Math.hypot(p[0] - 400 * 420 / 960, p[1] - 300 * 420 / 960) < 22 * 420 / 960);
  const dl = (await slice(page, 'dimText', 'line', 0)).J.flat().filter(inDim), da = (await slice(page, 'dimTextAlone', 'line', 0)).J.flat().filter(inDim);
  const dL = dl.reduce((a, pl) => a + len(pl), 0), dA = da.reduce((a, pl) => a + len(pl), 0);
  check('lineDimText: numbers touching a dimension line are traced as text', dA > 5 && dL > dA * .6 && dl.length >= da.length * .6, Math.round(dL * 10) / 10 + ' mm in ' + dl.length + ' strokes vs ' + Math.round(dA * 10) / 10 + ' mm in ' + da.length + ' alone');
  // Sharp corners stay sharp in Line art (CAD drawings), circles stay round
  r = await slice(page, 'corners', 'line', 0);
  const segD = (p, a, b) => { const dx = b[0] - a[0], dy = b[1] - a[1], l = dx * dx + dy * dy, t = l ? Math.max(0, Math.min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / l)) : 0; return Math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy) };
  const near = (p, J) => Math.min(...J.flat().map(pl => { let m = 1e9; for (let i = 1; i < pl.length; i++) m = Math.min(m, segD(p, pl[i - 1], pl[i])); return m }));
  const S2 = 420 / 960, CN = [[200, 150], [600, 150], [600, 450], [200, 450], [650, 200]].map(q => [q[0] * S2, q[1] * S2]), cd = CN.map(q => near(q, r.J));
  check('lineCorners: right-angle corners stay sharp (the line reaches the corner)', cd.every(d => d < .45), cd.map(d => d.toFixed(2)).join(' ') + ' mm from each corner');
  const circ = r.J.flat().filter(pl => pl.every(q => Math.hypot(q[0] - 780 * S2, q[1] - 360 * S2) < 40)); let worst = 0;
  circ.forEach(pl => pl.forEach(q => { worst = Math.max(worst, Math.abs(Math.hypot(q[0] - 780 * S2, q[1] - 360 * S2) - 60 * S2)) }));
  check('lineRound: a circle stays round (no corners cut into it)', circ.length >= 1 && worst < .5, circ.length + ' lines, worst radius error ' + worst.toFixed(2) + ' mm');
  // Notes: a photo of handwritten notes on ruled paper
  r = await slice(page, 'notes', 'notes', 0);
  const nl = r.J.flat(), bb = pl => { const xs = pl.map(p => p[0]), ys = pl.map(p => p[1]); return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)] };
  check('notesRuled: printed ruled lines and the margin line are not drawn', nl.length > 0 && !nl.some(pl => { const b = bb(pl); return b[2] - b[0] > 80 || b[3] - b[1] > 80 }), nl.length + ' strokes; longest span ' + Math.round(Math.max(0, ...nl.map(pl => { const b = bb(pl); return Math.max(b[2] - b[0], b[3] - b[1]) }))) + ' mm');
  const ref = (await slice(page, 'notesClean', 'notes', 0)).J.flat(), lN = nl.reduce((a, pl) => a + len(pl), 0), lR = ref.reduce((a, pl) => a + len(pl), 0);
  check('notesText: the writing is all traced (same ink as the same text on clean paper)', lR > 100 && Math.abs(lN - lR) / lR < .25 && nl.length > ref.length * .6, Math.round(lN) + ' mm vs ' + Math.round(lR) + ' mm clean; ' + nl.length + ' vs ' + ref.length + ' strokes');
  const all = nl.map(bb), ext = [Math.min(...all.map(b => b[0])), Math.min(...all.map(b => b[1])), Math.max(...all.map(b => b[2])), Math.max(...all.map(b => b[3]))];
  const rx = [Math.min(...ref.map(bb).map(b => b[0])), Math.max(...ref.map(bb).map(b => b[2]))];
  check('notesPage: the page is cropped and enlarged to the sheet (table, edges and binder holes left out)', (ext[2] - ext[0]) > (rx[1] - rx[0]) * 1.08 && r.ms < 6000, 'writing spans ' + Math.round(ext[2] - ext[0]) + ' mm (clean picture ' + Math.round(rx[1] - rx[0]) + ' mm), ' + Math.round(r.ms) + ' ms');
  const ui = await page.evaluate(() => { __t.go('style'); document.querySelector('.mc[data-m="notes"]').click(); const v = e => getComputedStyle(document.querySelector(e)).display !== 'none'; return [v('#tPen'), !v('#tCol'), !v('#tFit'), /px grid/.test(document.querySelector('#detv').textContent)] });
  check('notesUI: Notes mode shows the pen picker and hides colour and fit options', ui.every(Boolean), JSON.stringify(ui));
  const ph = await page.evaluate(() => { __t.setImg(0); __t.setStyle('line', 0); const J = __t.gen(); return J.flat().length });
  check('linePhoto: Line art on a photo still finishes', ph >= 0, '');
  check('no page errors', errors.length === 0, errors.join('; '));
  await browser.close(); finish();
})();
