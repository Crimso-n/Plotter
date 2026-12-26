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
  check('tokens: light values', JSON.stringify(L) === JSON.stringify(['#F1F2EE', '#FBFBF8', '#141516', '#565B5C', '#C9CCC5', '#1F35FF']), JSON.stringify(L));
  await page.evaluate(() => __t.setTheme('dark'));
  const D = await tok();
  check('tokens: dark values', JSON.stringify(D) === JSON.stringify(['#121314', '#1C1E1F', '#F1F2EE', '#A6ABA8', '#3A3E3F', '#5C8FFF']), JSON.stringify(D));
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
  check('mat: painted in --bg (light #F1F2EE)', lt.mat.join() === '241,242,238,255', lt.mat.join());
  check('mat: follows theme switch (dark #121314)', dk.mat.join() === '18,19,20,255', dk.mat.join());
  await page.evaluate(() => __t.setTheme('light')); await page.waitForTimeout(400);
  // the preview is the machine seen from above with the front at the bottom. Positions below are mm from the bed's back left corner,
  // so slot 1 (machine Y 81) is 297 - 81 = 216 mm down, slot 4 (Y 216) 81 mm down
  const hx = c => { const h = c.replace('#', ''); return [0, 2, 4].map(i => parseInt(h.slice(i, i + 2), 16)).join() };
  const look = pts => page.evaluate(async pts => { await new Promise(r => setTimeout(r, 250)); const b = __t.board(), g = document.getElementById('cv').getContext('2d');
    return pts.map(p => { const d = g.getImageData(Math.round((p[0] - b.VX) * b.sc * b.dpr), Math.round((p[1] - b.VY) * b.sc * b.dpr), 1, 1).data; return [d[0], d[1], d[2]].join() }) }, pts);
  const scrub = mm => page.evaluate(mm => { const r = document.getElementById('scrub'); r.value = Math.round(mm / __t.tot() * 1000); r.dispatchEvent(new Event('input', { bubbles: true })) }, mm);
  await page.evaluate(() => { __t.program([[[[60, 100], [90, 100]]], [], [], []]); __t.go('preview') }); await page.waitForTimeout(300); await scrub(0);
  const pens = (await page.evaluate(() => __t.PENS().map(p => p.c))).map(hx), rackPens = await look([[-23, 212], [-23, 167], [-23, 122], [-23, 77]]);
  check('previewRack: slot 1 at the bottom (front), slot 4 at the top', rackPens.join(' ') === pens.join(' '), rackPens.join(' ') + ' for pens ' + pens.join(' '));
  const slotCol = hx('#C9CCC5'), wall = hx('#FBFBF8'), lz = [];
  for (const y of [216, 171, 126, 81]) lz.push((await look([[-23, y + 15], [-13, y + 15], [-13, y], [-13, y - 15]])).map(c => c === slotCol ? 'open' : c === wall ? 'wall' : c).join(' '));
  check('previewRack: every L runs 15 mm down, then right to the paper', lz.every(z => z === 'open open wall wall'), lz.join(' / '));
  // picking pen 1: 8 mm to the lane, 81 mm along it, then 12 mm of picture time for the swap itself
  await scrub(89 + 12 * .25); const p1 = await look([[-23, 224], [-23, 208]]); await scrub(89 + 12 * .7); const p2 = await look([[-6, 227], [-23, 212]]); await scrub(101.5); const p3 = await look([[8, 231]]);
  check('previewSwap: the pen leaves its slot down the L, then right to the holder', p1[0] === pens[0] && p1[1] !== pens[0] && p2[0] === pens[0] && p2[1] !== pens[0] && p3[0] === pens[0], [p1, p2, p3].join(' / ') + ' for pen ' + pens[0]);
  // the job ends with the park, 81 mm along the lane, 8 mm to the corner and 2 mm of picture time: 92 mm before the end the pen is nearly parked
  await page.evaluate(() => { const r = document.getElementById('scrub'); r.value = Math.round((__t.tot() - 92) / __t.tot() * 1000); r.dispatchEvent(new Event('input', { bubbles: true })) });
  const back = await look([[8, 206], [-23, 210]]);
  check('previewSwap: after parking the holder stands beside the slot again', back[0] !== '255,255,255' && back[1] === pens[0], back.join(' / '));
  await scrub(0);
  // the longest slide, 30 mm: the way out moves down with it, and the next slot's L must not cover the slot numbers
  await page.click('#gear'); await page.waitForTimeout(300);
  const slide = async (dir, n) => { for (let i = 0; i < n; i++) await page.$$eval('#setl .srow', (rs, dir) => rs.find(r => r.querySelector('.sl').textContent === 'Slide along L').querySelector('button[aria-label="' + dir + '"]').click(), dir);
    await page.evaluate(() => __t.program([[[[60, 100], [90, 100]]], [], [], []])); await scrub(0) };
  await slide('Decrease', 15);
  const sl = await look([[-13, 246], [-13, 231]]), nums = [];
  check('previewRack: changing Slide along L redraws the L', sl[0] === slotCol && sl[1] === wall, sl.join(' '));
  for (const y of [216, 171, 126, 81]) { const g = []; for (let dx = -3; dx <= 3; dx += .5) for (let dy = -18.5; dy <= -16; dy += .5) g.push([-23 + dx, y + dy]); nums.push((await look(g)).some(c => c.split(',').every(v => v < 150))) } // the slot's own grey is about 200
  check('previewRack: the slot numbers stay readable with a long slide', nums.every(Boolean), nums.join(' '));
  await slide('Increase', 15); await page.keyboard.press('Escape'); await page.waitForTimeout(300);
  // rulers count from the front left corner: the long 50 mm tick is 50 mm above the front edge
  const inked = cs => cs.some(c => c.split(',').every(v => v < 120)), dark = async (x, y) => inked(await look([-1, 0, 1].map(k => [x, y + k * .4])));
  check('rulers: Y counts up from the front', await dark(-52, 247) && !(await dark(-52, 250)), '');
  // small paper lies in the front left corner, rulers along it
  await page.evaluate(() => __t.go('image')); await page.waitForTimeout(200); await page.click('#paperBox button:text-is("A4")'); await page.waitForTimeout(200);
  const note = await page.$eval('#paperBox .note', e => e.textContent);
  check('paperSpot: the Image step says where the paper goes', /front left corner/.test(note), note);
  await page.evaluate(() => { __t.program([[[[60, 100], [90, 100]]], [], [], []]); __t.go('preview') }); await page.waitForTimeout(400);
  const pap = hx(await page.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue('--paper').trim())), a4 = (await look([[150, 290], [150, 95], [150, 60], [330, 290]])).map(c => c === pap ? 'paper' : 'bed');
  check('previewPaper: A4 lies in the front left corner of the bed', a4.join(' ') === 'paper paper bed bed', a4.join(' '));
  check('rulers: along the A4 sheet, not the empty bed', await dark(-52, 97) && !(await dark(-52, 47)) && inked(await look([[49.6, 80], [50, 80], [50.4, 80]])) && !inked(await look([[49.6, -7], [50, -7], [50.4, -7]])), '');
  await page.evaluate(() => __t.go('plot')); await page.waitForTimeout(200);
  const ph = await page.$eval('.pane[data-p=plot] .help', e => e.textContent);
  check('paperSpot: the Plot step says it again before sending', /A4/.test(ph) && /front left corner/.test(ph), ph);
  await page.evaluate(() => __t.go('image')); await page.click('#paperBox button:text-is("A3")');
  check('no page errors', errors.length === 0, errors.join('; '));
  await browser.close();
  const rm = await openApp({ width: 390, height: 844 }, { reducedMotion: 'reduce' });
  const dur = await rm.page.$eval('.steps button', b => getComputedStyle(b).transitionDuration);
  check('reducedMotion: transitions are 0s', /^0s(, 0s)*$/.test(dur), dur);
  await rm.browser.close(); finish();
})();
