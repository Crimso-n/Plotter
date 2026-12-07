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
  check('lookPencil: faint, 0.35 mm, solid line (no texture gaps)', !lk[0].tex && lk[0].alpha < .5 && lk[0].lw === .35, JSON.stringify(lk[0]));
  check('lookCrayon: 1.2 mm, solid line (no texture gaps)', !lk[1].tex && lk[1].lw === 1.2, JSON.stringify(lk[1]));
  check('lookFineliner: solid and strong', !lk[2].tex && lk[2].alpha > .85, JSON.stringify(lk[2]));
  await page.evaluate(() => __t.go('style')); await page.click('#doSlice'); await page.waitForTimeout(3500); await page.waitForTimeout(1500);
  check('previewRenders: slicing and playing with a crayon and a pencil loaded', (await page.evaluate(() => __t.G().length)) > 100, '');
  await page.evaluate(() => { const s = document.querySelector('#scrub'); s.value = 1000; s.dispatchEvent(new Event('input')) }); await page.waitForTimeout(300);
  const fig = await page.evaluate(() => ({ d: document.querySelector('#sDraw').textContent, g: document.querySelector('#gcount').textContent, tab: getComputedStyle(document.querySelector('#sDraw')).fontVariantNumeric }));
  const grouped = v => /^\d{1,3}([,.\u00a0\u202f ]\d{3})*$/.test(v);
  check('figures: big preview numbers are grouped (274,122) in tabular figures', grouped(fig.d) && fig.d.length > 4 && /^Line [\d,.\u00a0\u202f ]+ of [\d,.\u00a0\u202f ]+$/.test(fig.g) && /[,.\u00a0\u202f ]/.test(fig.g) && /tabular-nums/.test(fig.tab), JSON.stringify(fig));
  // Zoom: the preview redraws at the zoomed scale (real detail, not a blown-up picture)
  {
    const b0 = await page.evaluate(() => __t.board()), box = await page.locator('#cv').boundingBox();
    await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
    for (let i = 0; i < 5; i++) { await page.mouse.wheel(0, -200); await page.waitForTimeout(60) }
    await page.waitForTimeout(300);
    const b1 = await page.evaluate(() => __t.board());
    check('zoomWheel: scrolling up over the preview zooms in and redraws sharper', b1.sc > b0.sc * 1.8 && b1.W === b0.W, b0.sc.toFixed(2) + ' -> ' + b1.sc.toFixed(2));
    await page.mouse.down(); await page.mouse.move(box.x + box.width / 2 - 120, box.y + box.height / 2 - 60, { steps: 5 }); await page.mouse.up(); await page.waitForTimeout(200);
    const b2 = await page.evaluate(() => __t.board());
    check('zoomPan: dragging moves around the zoomed preview', b2.px > b1.px + 50 && b2.py > b1.py + 20, JSON.stringify([b1.px, b1.py, b2.px, b2.py]));
    await page.click('#zfit'); await page.waitForTimeout(200);
    const b3 = await page.evaluate(() => __t.board());
    check('zoomFit: the fit button shows the whole sheet again', Math.abs(b3.sc - b0.sc) < 1e-6 && b3.px === 0 && b3.py === 0, JSON.stringify(b3));
    await page.click('#zin'); await page.click('#zin'); await page.waitForTimeout(200);
    const b4 = await page.evaluate(() => __t.board()); await page.click('#zout'); await page.waitForTimeout(200);
    const b5 = await page.evaluate(() => __t.board());
    check('zoomButtons: + and - zoom in and out', b4.sc > b0.sc * 1.5 && b5.sc < b4.sc && b5.sc > b0.sc, [b0.sc, b4.sc, b5.sc].map(v => v.toFixed(2)).join(' '));
    const pinch = await page.evaluate(async () => { const cv = document.querySelector('#cv'), r = cv.getBoundingClientRect(), cx = r.left + r.width / 2, cy = r.top + r.height / 2;
      document.querySelector('#zfit').click(); await new Promise(f => setTimeout(f, 100)); const s0 = __t.board().sc;
      const ev = (t, id, x) => cv.dispatchEvent(new PointerEvent(t, { pointerId: id, clientX: x, clientY: cy, bubbles: true, pointerType: 'touch', isPrimary: id === 1 }));
      ev('pointerdown', 1, cx - 20); ev('pointerdown', 2, cx + 20); for (let k = 1; k <= 6; k++) { ev('pointermove', 1, cx - 20 - k * 15); ev('pointermove', 2, cx + 20 + k * 15) } ev('pointerup', 1, cx - 110); ev('pointerup', 2, cx + 110);
      await new Promise(f => setTimeout(f, 200)); return [s0, __t.board().sc] });
    check('zoomPinch: pinching out on a touch screen zooms in', pinch[1] > pinch[0] * 2.5, pinch.map(v => v.toFixed(2)).join(' -> '));
    await page.click('#zfit');
  }
  // Task 5: editing pens
  await page.evaluate(() => localStorage.clear()); await reload(page);
  await page.click('#gear'); await page.waitForTimeout(300);
  const n0 = await page.evaluate(() => __t.LIB().length);
  await page.click('#setl button.addpen');  await page.waitForTimeout(200);
  check('uiAddPen: Add pen adds a pen to the library', (await page.evaluate(() => __t.LIB().length)) === n0 + 1, '');
  const last = '#setl .lpen >> nth=-1 >> ';
  await page.selectOption(last + 'select[aria-label="Pen type"]', 'crayon'); await page.waitForTimeout(150);
  let np = await page.evaluate(() => __t.LIB()[__t.LIB().length - 1]);
  check('uiType: choosing Crayon sets 1.2 mm and strength 0.65', np.t === 'crayon' && np.w === 1.2 && np.s === .65, JSON.stringify(np));
  await page.$eval(last + 'input[aria-label="Pen colour"]', i => { i.value = '#ff0000'; i.dispatchEvent(new Event('input', { bubbles: true })); i.dispatchEvent(new Event('change', { bubbles: true })) });
  await page.fill(last + 'input[aria-label="Pen name"]', 'Red crayon'); await page.press(last + 'input[aria-label="Pen name"]', 'Tab');
  np = await page.evaluate(() => __t.LIB()[__t.LIB().length - 1]);
  check('uiColour: the colour picker sets any colour', np.c === '#ff0000', np.c);
  check('uiName: the pen can be renamed', np.n === 'Red crayon', np.n);
  await page.keyboard.press('Escape'); await page.evaluate(() => __t.go('style')); await page.waitForTimeout(300);
  await page.selectOption('.prow select[aria-label="Pen in slot 2"]', np.id); await page.waitForTimeout(200);
  check('uiAssign: slot 2 takes the new pen', (await page.evaluate(() => __t.RACK()[1])) === np.id && (await page.evaluate(() => __t.PENS()[1].n)) === 'Red crayon', '');
  await page.click('#gear'); await page.waitForTimeout(300);
  await page.click(last + 'button[aria-label="Delete pen"]'); await page.waitForTimeout(200);
  check('uiDeleteLoaded: a pen in the rack cannot be deleted', (await page.evaluate(() => __t.LIB().length)) === n0 + 1, '');
  await page.keyboard.press('Escape');
  await reload(page);
  check('uiPersist: library and rack survive reload', (await page.evaluate(() => __t.PENS()[1].n)) === 'Red crayon', '');
  const unl = await page.evaluate(() => { document.querySelector('#gear').click(); return [...document.querySelectorAll('#setl .lpen input,#setl .lpen select,#setl .lpen button')].filter(e => !e.getAttribute('aria-label') && !e.textContent.trim()).length });
  check('uiLabels: every pen control is labelled', unl === 0, unl + ' unlabelled');
  await page.keyboard.press('Escape');
  // Final review: pen names are shown as text, never as markup
  await page.click('#gear'); await page.waitForTimeout(300);
  await page.fill('#setl .lpen >> nth=0 >> input[aria-label="Pen name"]', '<img src=x onerror="window.__x=1">Cyan'); await page.press('#setl .lpen >> nth=0 >> input[aria-label="Pen name"]', 'Tab'); await page.waitForTimeout(300);
  await page.keyboard.press('Escape');
  check('penNameText: a pen name with markup is shown as text', await page.evaluate(() => !window.__x && !document.querySelector('#pens img')), '');
  // Preview tone: on a small screen, thin lines must not look darker than the plot will be
  {
    const ph = await browser.newPage({ viewport: { width: 412, height: 915 }, deviceScaleFactor: 2.625 });
    await ph.goto(page.url()); await ph.waitForTimeout(3000);
    await ph.evaluate(() => { const c = document.createElement('canvas'); c.width = 960; c.height = 679; const g = c.getContext('2d'); g.fillStyle = '#fff'; g.fillRect(0, 0, 960, 679); g.fillStyle = '#111'; g.fillRect(0, 0, 40, 40); g.fillStyle = 'rgb(240,200,190)'; g.fillRect(480, 0, 480, 679); __t.setPic(c); __t.setStyle('pixel', 1); __t.go('style') });
    await ph.click('#doSlice'); await ph.waitForTimeout(4000);
    await ph.evaluate(() => { const s = document.querySelector('#scrub'); s.value = 1000; s.dispatchEvent(new Event('input')) }); await ph.waitForTimeout(500);
    const L = await ph.evaluate(() => { const b = __t.board(), cv = document.querySelector('#cv'), g = cv.getContext('2d'), X = x => (x - b.VX) * b.sc * b.dpr, Y = y => (y - b.VY) * b.sc * b.dpr;
      const d = g.getImageData(Math.round(X(260)), Math.round(Y(80)), Math.round(140 * b.sc * b.dpr), Math.round(140 * b.sc * b.dpr)).data; let s = 0; for (let i = 0; i < d.length; i += 4) s += .3 * d[i] + .59 * d[i + 1] + .11 * d[i + 2]; return s / (d.length / 4) / 255 });
    check('previewTone: light pink previews light on a phone-sized screen', L > .7, 'mean lightness ' + L.toFixed(2) + ' (pink is about .83)');
    await ph.close();
  }
  await page.evaluate(() => localStorage.clear()); await reload(page);
  check('no page errors', errors.length === 0, errors.join('; '));
  await browser.close(); finish();
})();
