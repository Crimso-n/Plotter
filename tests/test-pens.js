const { openApp, check, finish } = require('./harness');
const reload = async page => { await page.reload(); await page.waitForTimeout(3000) };
(async () => {
  const { browser, page, errors } = await openApp({ width: 1440, height: 900 });
  await page.evaluate(() => localStorage.clear()); await reload(page);
  // Task 1: pen model
  let P = await page.evaluate(() => __t.PENS().map(p => ({ n: p.n, w: p.w, s: p.s, t: p.t })));
  check('pensDefault: 4 fineliners C/M/Y/K', JSON.stringify(P.map(p => p.n)) === '["Cyan","Magenta","Yellow","Black"]' && P.every(p => p.w === 0.4 && p.s === 0.95 && p.t === 'fine'), JSON.stringify(P));
  await page.evaluate(() => { __t.LIB().push({ id: 'x', n: 'Red crayon', t: 'crayon', c: '#dd2222', w: 1.2, s: .65 }); __t.RACK()[1] = 'x'; __t.penSync(); __t.penSave() });
  await reload(page);
  P = await page.evaluate(() => __t.PENS()[1]);
  check('pensPersist: custom pen in slot 2 survives reload', P && P.n === 'Red crayon' && P.w === 1.2 && P.c === '#dd2222', JSON.stringify(P));
  await page.evaluate(() => localStorage.setItem('pens', '{bad'));
  const errs0 = errors.length; await reload(page);
  P = await page.evaluate(() => __t.PENS().map(p => p.n));
  check('pensBadStorage: broken storage falls back to defaults', JSON.stringify(P) === '["Cyan","Magenta","Yellow","Black"]' && errors.length === errs0, JSON.stringify(P) + ' ' + errors.slice(errs0).join(';'));
  await page.evaluate(() => localStorage.clear()); await reload(page);
  check('no page errors', errors.length === 0, errors.join('; '));
  await browser.close(); finish();
})();
