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
  // Task 2: colour mixing from the loaded pens
  const mx = (r, g, b) => page.evaluate(c => __t.mixFor(c[0], c[1], c[2]), [r, g, b]);
  let a = await mx(20, 20, 20);
  check('mixBlack: black comes from the black pen', a[3] >= .8 && a[0] + a[1] + a[2] < a[3], JSON.stringify(a));
  a = await mx(242, 195, 24);
  check('mixYellow: yellow comes from the yellow pen', a[2] > .7 && a[0] < .15 && a[1] < .15 && a[3] < .15, JSON.stringify(a));
  a = await mx(255, 255, 255);
  check('mixWhite: white needs no ink', a.every(v => v < .03), JSON.stringify(a));
  a = await page.evaluate(() => { const L = __t.LIB(); L.push({ id: 'pb', n: 'Pencil', t: 'pencil', c: '#2a2a2a', w: .35, s: .4 }); for (let i = 0; i < 4; i++) __t.RACK()[i] = 'pb'; __t.penSync(); const r = __t.mixFor(0, 0, 0); L.pop(); __t.RACK().splice(0, 4, 'c', 'm', 'y', 'k'); __t.penSync(); return r });
  check('mixWeak: pencils alone on black stay within 0..1', a.every(v => isFinite(v) && v >= 0 && v <= 1), JSON.stringify(a));
  // Task 3: width-aware hatching
  const hc = await page.evaluate(() => [__t.hatch(0, 0, 4, 0, .5, .4).length, __t.hatch(0, 0, 4, 0, .5, 1.2).length]);
  check('hatchWidth: a crayon (1.2 mm) needs fewer lines than a fineliner (0.4 mm)', hc[1] < hc[0], JSON.stringify(hc));
  const sp = await page.evaluate(() => [__t.spiral(0, 0, 6, .6, .4).length, __t.spiral(0, 0, 6, .6, 1.2).length]);
  check('spiralWidth: a wide pen draws fewer spiral turns', sp[1] < sp[0], JSON.stringify(sp));
  // Task 4: the preview looks like the material
  const lk = await page.evaluate(() => { const L = __t.LIB(); L.push({ id: 'pc', n: 'Pencil', t: 'pencil', c: '#2a2a2a', w: .35, s: .4 }, { id: 'cr', n: 'Crayon', t: 'crayon', c: '#cc3322', w: 1.2, s: .65 }); __t.RACK()[3] = 'pc'; __t.RACK()[0] = 'cr'; __t.penSync(); return [__t.penLook(3), __t.penLook(0), __t.penLook(1)] });
  check('lookPencil: grainy, faint, 0.35 mm', lk[0].tex === 'grain' && lk[0].alpha < .5 && lk[0].lw === .35, JSON.stringify(lk[0]));
  check('lookCrayon: waxy and 1.2 mm', lk[1].tex === 'wax' && lk[1].lw === 1.2, JSON.stringify(lk[1]));
  check('lookFineliner: solid', lk[2].tex === 'solid' && lk[2].alpha > .85, JSON.stringify(lk[2]));
  await page.evaluate(() => __t.go('style')); await page.click('#doSlice'); await page.waitForTimeout(3500); await page.waitForTimeout(1500);
  check('previewRenders: slicing and playing with a crayon and a pencil loaded', (await page.evaluate(() => __t.G().length)) > 100, '');
  await page.evaluate(() => localStorage.clear()); await reload(page);
  check('no page errors', errors.length === 0, errors.join('; '));
  await browser.close(); finish();
})();
