const { openApp, check, finish } = require('./harness');
const openSet = async (page) => { await page.click('#gear'); await page.waitForTimeout(300) };
const rowText = (page, label) => page.$$eval('#setl .srow', (rs, label) => { const r = rs.find(r => r.querySelector('.sl') && r.querySelector('.sl').textContent.trim() === label); return r ? r.textContent : null }, label);
(async () => {
  const { browser, page, errors } = await openApp({ width: 1440, height: 900 });
  await page.evaluate(() => localStorage.clear());
  await page.reload(); await page.waitForTimeout(3000);
  await openSet(page);
  const heads = await page.$$eval('#setl .gh', hs => hs.map(h => h.textContent.trim()));
  check('settingsSections: six sections in order', JSON.stringify(heads) === JSON.stringify(['Appearance', 'Machine', 'Pen lift', 'Pen rack', 'Pens', 'Plotter']), JSON.stringify(heads));
  const r1 = await rowText(page, 'Steps per mm');
  check('stepsReadout: 80 steps/mm at defaults', !!r1 && r1.includes('80 steps/mm'), r1);
  await page.$$eval('#setl .srow', rs => { const r = rs.find(r => r.querySelector('.sl') && r.querySelector('.sl').textContent.trim() === 'Microsteps'); if (!r) return; [...r.querySelectorAll('button')].find(b => b.textContent.trim() === '32').click() });
  await page.waitForTimeout(200);
  const r2 = await rowText(page, 'Steps per mm');
  check('stepsReadout: 160 steps/mm at 1/32', !!r2 && r2.includes('160 steps/mm'), r2);
  const host = await page.$eval('#setl input[aria-label="Plotter address"]', i => i.value).catch(() => null);
  check('plotter: address field defaults to esp3d.local', host === 'esp3d.local', String(host));
  check('noPulleyOnPlot: no pulley stepper outside settings', await page.evaluate(() => !document.querySelector('#tm') && !document.querySelector('#tp')), '');
  // persist pen-down angle 30 -> 35
  await page.$$eval('#setl .srow', rs => { const r = rs.find(r => r.querySelector('.sl') && r.querySelector('.sl').textContent.trim() === 'Pen down angle'); if (!r) return; r.querySelector('button[aria-label="Increase"]').click() });
  await page.waitForTimeout(200);
  await page.reload(); await page.waitForTimeout(3000); await openSet(page);
  const pd = await rowText(page, 'Pen down angle');
  check('persist: pen down angle survives reload', !!pd && pd.includes('35°'), pd);
  const unl = await page.$$eval('#setl button', bs => bs.filter(b => !b.textContent.trim() && !b.getAttribute('aria-label')).length);
  check('labels: every settings button has text or aria-label', unl === 0, unl + ' unlabelled');
  // paper lives on the Image step
  await page.keyboard.press('Escape'); await page.evaluate(() => __t.go('image')); await page.waitForTimeout(300);
  const paper = await page.$$eval('.pane[data-p=image] button', bs => bs.map(b => b.textContent.trim()));
  check('paperOnImage: A3/A4 and orientation on the Image step', ['A3', 'A4', 'A5', 'A6', 'Landscape', 'Portrait'].every(t => paper.includes(t)), paper.join('|'));
  check('no page errors', errors.length === 0, errors.join('; '));
  await page.evaluate(() => localStorage.clear());
  await browser.close(); finish();
})();
