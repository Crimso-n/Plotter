const { openApp, check, finish } = require('./harness');
function lum(hex){const c=hex.replace('#','').match(/../g).map(h=>parseInt(h,16)/255).map(v=>v<=.03928?v/12.92:Math.pow((v+.055)/1.055,2.4));return .2126*c[0]+.7152*c[1]+.0722*c[2]}
function ratio(a,b){const x=lum(a),y=lum(b);return (Math.max(x,y)+.05)/(Math.min(x,y)+.05)}
(async () => {
  const { browser, page, errors } = await openApp({ width: 1440, height: 900 });
  // startsOnImage: the app slices on launch but opens on step 1
  const boot = await page.evaluate(() => ({ step: document.getElementById('app').dataset.step, lines: __t.G().length }));
  check('startsOnImage: opens on Image with a sliced job ready', boot.step === 'image' && boot.lines > 0, JSON.stringify(boot));
  // stepBar
  const steps = await page.$$eval('.steps button', bs => bs.map(b => ({ t: b.textContent.replace(/\d/g, '').trim(), cur: b.getAttribute('aria-current') })));
  check('stepBar: 4 labelled steps', JSON.stringify(steps.map(s => s.t)) === JSON.stringify(['Image', 'Style', 'Preview', 'Plot']), JSON.stringify(steps));
  check('stepBar: one aria-current="step"', steps.filter(s => s.cur === 'step').length === 1, JSON.stringify(steps));
  // tokens + contrast
  const tok = async () => page.evaluate(() => { const c = getComputedStyle(document.documentElement); return ['--bg', '--panel', '--ink', '--pencil', '--rule', '--accent'].map(k => c.getPropertyValue(k).trim()) });
  await page.evaluate(() => __t.setTheme('light'));
  const L = await tok();
  check('tokens: light values', JSON.stringify(L) === JSON.stringify(['#E9EBF1', '#F4F5F9', '#141A33', '#5A5F75', '#D9DCE6', '#0F1733']), JSON.stringify(L));
  await page.evaluate(() => __t.setTheme('dark'));
  const D = await tok();
  check('tokens: dark values', JSON.stringify(D) === JSON.stringify(['#0C0F1C', '#161A2C', '#E8EAF3', '#9AA0B8', '#2A2F47', '#E8EAF3']), JSON.stringify(D));
  for (const [n, T] of [['light', L], ['dark', D]]) {
    if (T.some(v => !/^#[0-9A-F]{6}$/i.test(v))) { check('contrast ' + n, false, 'tokens missing'); continue }
    const [bg, panel, ink, pencil, , accent] = T;
    const r = [ratio(ink, bg), ratio(pencil, bg), ratio(pencil, panel), ratio(accent, panel)];
    check('contrast ' + n + ': all ≥ 4.5', r.every(x => x >= 4.5), r.map(x => x.toFixed(2)).join(','));
  }
  await page.evaluate(() => __t.setTheme('light'));
  // noGlass
  const glass = await page.evaluate(() => [...document.querySelectorAll('*')].filter(e => { const b = getComputedStyle(e).backdropFilter; return b && b !== 'none' }).length + document.querySelectorAll('.blob').length);
  check('noGlass: no backdrop-filter or blobs', glass === 0, glass + ' elements');
  // labels
  const unl = await page.$$eval('button', bs => bs.filter(b => !b.textContent.trim() && !b.getAttribute('aria-label')).map(b => b.outerHTML.slice(0, 80)));
  check('labels: every button has text or aria-label', unl.length === 0, unl.slice(0, 3).join(' | '));
  // nextFlow
  await page.evaluate(() => __t.go('image')); await page.waitForTimeout(300);
  await page.click('.pane[data-p=image] .next'); await page.waitForTimeout(300);
  const cur = await page.$eval('.steps button[aria-current=step]', b => b.textContent.replace(/\d/g, '').trim());
  check('nextFlow: Next on Image goes to Style', cur === 'Style', cur);
  const prim = await page.$eval('.pane[data-p=style] .primary', b => b.textContent.trim());
  check('nextFlow: Style primary reads "Slice"', prim === 'Slice', prim);
  // noHScroll on all widths, every step
  for (const w of [375, 768, 1024, 1440]) {
    await page.setViewportSize({ width: w, height: w < 800 ? 812 : 900 });
    let bad = [];
    for (const s of ['image', 'style', 'preview', 'plot']) { await page.evaluate(s => __t.go(s), s); await page.waitForTimeout(250); const o = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth); if (o > 0) bad.push(s + ':' + o) }
    check('noHScroll @' + w, bad.length === 0, bad.join(','));
  }
  // targets at 375
  await page.setViewportSize({ width: 375, height: 812 });
  let small = [];
  for (const s of ['image', 'style', 'preview', 'plot']) {
    await page.evaluate(s => __t.go(s), s); await page.waitForTimeout(250);
    small = small.concat(await page.$$eval('button', bs => bs.filter(b => { const r = b.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(b).visibility !== 'hidden' && (r.width < 44 || r.height < 44) }).map(b => (b.getAttribute('aria-label') || b.textContent.trim()).slice(0, 20) + ' ' + Math.round(b.getBoundingClientRect().width) + 'x' + Math.round(b.getBoundingClientRect().height))));
  }
  small = [...new Set(small)];
  check('targets: buttons ≥ 44×44 at 375', small.length === 0, small.slice(0, 8).join(', '));
  // pre-delivery checklist (Task 7)
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.evaluate(() => __t.go('style')); await page.waitForTimeout(300); await page.click('#gear'); await page.waitForTimeout(300);
  const mism = await page.$$eval('.seg button, button.tg, #trav', bs => bs.filter(b => b.getClientRects().length).filter(b => b.getAttribute('aria-pressed') !== String(b.classList.contains('on'))).map(b => (b.textContent.trim() || b.getAttribute('aria-label') || b.id).slice(0, 18)));
  check('a11y: toggles and segments announce their state (aria-pressed)', mism.length === 0, mism.slice(0, 6).join(', '));
  await page.keyboard.press('Escape');
  const active = await page.evaluate(() => [...document.styleSheets].some(ss => { let rs = []; try { rs = [...ss.cssRules] } catch (e) {} return rs.some(r => r.selectorText && /button:active|\.primary:active/.test(r.selectorText)) }));
  check('feedback: buttons have a pressed (:active) style', active, '');
  for (const [w, h] of [[844, 390], [667, 375]]) {
    await page.setViewportSize({ width: w, height: h }); let bad = [];
    for (const st of ['image', 'style', 'preview', 'plot']) { await page.evaluate(x => __t.go(x), st); await page.waitForTimeout(250); const o = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth); const vis = await page.$eval('.pane[data-p=' + st + '] .pfoot button', b => { const r = b.getBoundingClientRect(); return r.bottom <= innerHeight + 1 && r.height > 0 }); if (o > 0 || !vis) bad.push(st + (o > 0 ? ':hscroll' : ':cta-hidden')) }
    check('landscape ' + w + 'x' + h + ': no h-scroll, primary button visible', bad.length === 0, bad.join(','));
  }
  // threeD: the 3D source's live preview reacts to its sliders on the Style step
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.evaluate(() => __t.go('image')); await page.click('#src button[data-v="3d"]'); await page.waitForTimeout(800);
  await page.evaluate(() => __t.go('style')); await page.waitForTimeout(900);
  const hash = () => page.evaluate(() => { const c = document.getElementById('cvI'), d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let h = 0; for (let i = 0; i < d.length; i += 97) h = (h * 31 + d[i]) >>> 0; return h + ':' + c.width });
  const h0 = await hash();
  await page.evaluate(() => { const r = document.querySelector('#g-3d input[type=range]'); r.value = String(+r.value + 40); r.dispatchEvent(new Event('input', { bubbles: true })) });
  await page.waitForTimeout(900);
  const h1 = await hash();
  check('threeD: Style-step preview redraws when a slider moves', h0 !== h1, h0 + ' -> ' + h1);
  await page.evaluate(() => __t.go('image')); await page.click('#src button[data-v="img"]'); await page.waitForTimeout(500);
  // rulers + mat (Task 3)
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.evaluate(() => { __t.setTheme('light'); __t.go('preview'); __t.pause() }); await page.waitForTimeout(600);
  const px = (theme) => page.evaluate(async (theme) => {
    __t.setTheme(theme); await new Promise(r => setTimeout(r, 400));
    const b = __t.board(), cv = document.getElementById('cv'), g = cv.getContext('2d'), d = b.dpr;
    const X = x => (x - b.VX) * b.sc * d, Y = y => (y - b.VY) * b.sc * d;
    const hex = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
    const pen = hex(getComputedStyle(document.documentElement).getPropertyValue('--pencil').trim());
    const x0 = Math.round(X(0)), x1 = Math.round(X(200)), y0 = Math.round(Y(-14)), y1 = Math.round(Y(-2));
    const im = g.getImageData(x0, y0, Math.max(1, x1 - x0), Math.max(1, y1 - y0)).data; let ticks = 0;
    for (let i = 0; i < im.length; i += 4) if (Math.abs(im[i] - pen[0]) + Math.abs(im[i + 1] - pen[1]) + Math.abs(im[i + 2] - pen[2]) < 60 && im[i + 3] > 200) ticks++;
    const m = g.getImageData(Math.round(X(-57)), Math.round(Y(-13)), 1, 1).data;
    return { ticks, mat: [m[0], m[1], m[2], m[3]] };
  }, theme);
  const lt = await px('light'), dk = await px('dark');
  check('rulers: ticks above the sheet (light)', lt.ticks >= 10, lt.ticks + ' tick pixels');
  check('rulers: ticks above the sheet (dark)', dk.ticks >= 10, dk.ticks + ' tick pixels');
  check('mat: painted in --bg (light #E9EBF1)', lt.mat.join() === '233,235,241,255', lt.mat.join());
  check('mat: follows theme switch (dark #0C0F1C)', dk.mat.join() === '12,15,28,255', dk.mat.join());
  await page.evaluate(() => __t.setTheme('light'));
  check('no page errors', errors.length === 0, errors.join('; '));
  await browser.close();
  const rm = await openApp({ width: 390, height: 844 }, { reducedMotion: 'reduce' });
  const dur = await rm.page.$eval('.steps button', b => getComputedStyle(b).transitionDuration);
  check('reducedMotion: transitions are 0s', /^0s(, 0s)*$/.test(dur), dur);
  await rm.browser.close(); finish();
})();
