const { openApp, check, finish } = require('./harness');
// Pictures are drawn here on a canvas (960 x 679, A3 shape) and handed to the app as "Your image".
const PICS = {
  ellipse: g => { g.fillStyle = '#fff'; g.fillRect(0, 0, 960, 679); g.save(); g.translate(480, 340); g.rotate(Math.PI / 6); g.fillStyle = '#111'; g.beginPath(); g.ellipse(0, 0, 300, 140, 0, 0, 7); g.fill(); g.restore() },
  thin: g => { g.fillStyle = '#fff'; g.fillRect(0, 0, 960, 679); g.strokeStyle = '#111'; g.lineWidth = 3; g.beginPath(); g.moveTo(80, 600); g.lineTo(880, 120); g.stroke() },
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
  check('no page errors', errors.length === 0, errors.join('; '));
  await browser.close(); finish();
})();
