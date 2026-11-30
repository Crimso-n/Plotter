const { openApp, check, finish } = require('./harness');
function lum(hex){const c=hex.replace('#','').match(/../g).map(h=>parseInt(h,16)/255).map(v=>v<=.03928?v/12.92:Math.pow((v+.055)/1.055,2.4));return .2126*c[0]+.7152*c[1]+.0722*c[2]}
function ratio(a,b){const x=lum(a),y=lum(b);return (Math.max(x,y)+.05)/(Math.min(x,y)+.05)}
(async () => {
  const { browser, page, errors } = await openApp({ width: 1440, height: 900 });
  // stepBar
  const steps = await page.$$eval('.steps button', bs => bs.map(b => ({ t: b.textContent.replace(/\d/g, '').trim(), cur: b.getAttribute('aria-current') })));
  check('stepBar: 4 labelled steps', JSON.stringify(steps.map(s => s.t)) === JSON.stringify(['Image', 'Style', 'Preview', 'Plot']), JSON.stringify(steps));
  check('stepBar: one aria-current="step"', steps.filter(s => s.cur === 'step').length === 1, JSON.stringify(steps));
  // tokens + contrast
  const tok = async () => page.evaluate(() => { const c = getComputedStyle(document.documentElement); return ['--bg', '--panel', '--ink', '--pencil', '--rule', '--accent'].map(k => c.getPropertyValue(k).trim()) });
  await page.evaluate(() => __t.setTheme('light'));
  const L = await tok();
  check('tokens: light values', JSON.stringify(L) === JSON.stringify(['#EDF0F2', '#FFFFFF', '#1D2125', '#5B646C', '#D3D8DC', '#0B7FA6']), JSON.stringify(L));
  await page.evaluate(() => __t.setTheme('dark'));
  const D = await tok();
  check('tokens: dark values', JSON.stringify(D) === JSON.stringify(['#14171A', '#1B1F23', '#E6E9EB', '#9AA3AA', '#2C3237', '#3BB4D8']), JSON.stringify(D));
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
  check('no page errors', errors.length === 0, errors.join('; '));
  await browser.close(); finish();
})();
