// Live monitor: after a send, the Plot step follows the job through ESP3D's [ESP701]json
const { openApp, check, finish } = require('./harness');
const { startMock } = require('./mock-esp3d');
const txt = (page, sel) => page.$eval(sel, e => e.textContent.trim()).catch(() => '(missing ' + sel + ')');
const cmds = m => m.reqs.filter(q => q.url.startsWith('/command')).map(q => decodeURIComponent(q.url.split('cmd=')[1] || '')).filter(c => c !== '[ESP701]json');
async function until(page, fn, ms) { const t0 = Date.now(); let v; while (Date.now() - t0 < ms) { v = await fn(); if (v) return v; await page.waitForTimeout(80) } return v }
(async () => {
  const { browser, page, errors } = await openApp({ width: 1440, height: 900 });
  await page.evaluate(() => { __t.setLVMS(150); __t.go('plot') }); await page.waitForTimeout(300);
  check('liveHidden: no monitor before a job', await page.$eval('#live', e => e.hidden).catch(() => false), '');

  let m = await startMock({});
  await page.evaluate(h => { __t.MK.host = h }, '127.0.0.1:' + m.port);
  await page.click('#plotSend');
  await until(page, async () => (await txt(page, '#sendState')) === 'Started on the plotter', 8000);
  const size = m.o.total701;
  check('liveShows: the monitor opens after the job starts', await until(page, () => page.$eval('#live', e => !e.hidden), 3000) === true, '');

  m.o.processed = Math.round(size / 2);
  await until(page, async () => (await txt(page, '#lvPct')) !== '0%', 3000);
  const pct = parseInt(await txt(page, '#lvPct'));
  check('liveProgress: shows about half done', pct >= 45 && pct <= 55, pct + '%');
  await until(page, () => page.evaluate(() => __t.dist() > __t.tot() * .2), 3000);
  const d = await page.evaluate(() => [__t.dist(), __t.tot()]);
  check('livePreview: the preview is drawn up to the pen, not past it', d[0] > d[1] * .2 && d[0] < d[1] * .8, d.join(' of '));
  // between polls the preview glides forward at the pen's speed instead of jumping
  const g = await page.evaluate(async () => { const s = []; for (let i = 0; i < 12; i++) { s.push(__t.dist()); await new Promise(r => setTimeout(r, 25)) } return s });
  m.o.processed = Math.round(size * .6);
  const g2 = await page.evaluate(async () => { const s = []; for (let i = 0; i < 40; i++) { s.push(__t.dist()); await new Promise(r => setTimeout(r, 20)) } return s });
  const steps = new Set(g2.map(v => v.toFixed(3))).size;
  check('liveSmooth: the preview moves in many small steps, not one jump', steps >= 6 && g2.every((v, i) => !i || v >= g2[i - 1] - 1e-6), steps + ' distinct values; start ' + g.length);
  check('liveState: says it is drawing', /^Drawing/.test(await txt(page, '#lvState')), await txt(page, '#lvState'));

  // pause: stream paused, then pen lifted after the queued moves finish
  await page.click('#lvPause');
  await until(page, async () => cmds(m).includes('M280 P0 S-1'), 3000);
  let c = cmds(m), ip = c.indexOf('[ESP701]action=PAUSE');
  const up = await page.evaluate(() => __t.MK.up), dn = await page.evaluate(() => __t.MK.dn);
  check('livePause: pauses the stream, waits for the moves, lifts the pen, servo off', ip >= 0 && c[ip + 1] === 'M400' && c[ip + 2] === 'M280 P0 S' + up && /^G4 P/.test(c[ip + 3]) && c[ip + 4] === 'M280 P0 S-1', c.slice(ip).join(' , '));
  check('livePause: button now reads Resume', (await txt(page, '#lvPause')) === 'Resume', await txt(page, '#lvPause'));
  await until(page, async () => /^Paused/.test(await txt(page, '#lvState')), 2000);
  check('livePause: state says paused', /^Paused/.test(await txt(page, '#lvState')), await txt(page, '#lvState'));

  const wasDown = await page.evaluate(() => __t.live().down);
  await page.click('#lvPause');
  await until(page, async () => cmds(m).includes('[ESP701]action=RESUME'), 3000);
  c = cmds(m); const ir = c.indexOf('[ESP701]action=RESUME');
  const before = c.slice(ip + 5, ir);
  check('liveResume: puts the pen back down if it was down, then resumes', wasDown ? before[0] === 'M280 P0 S' + dn && /^G4 P\d+/.test(before[1]) && before[2] === 'M280 P0 S-1' : before.length === 0, 'down=' + wasDown + ' : ' + before.join(' , '));
  check('liveResume: button reads Pause again', (await txt(page, '#lvPause')) === 'Pause', await txt(page, '#lvPause'));

  // done
  m.o.processed = size; m.o.stream = 'no stream';
  await until(page, async () => /^Done/.test(await txt(page, '#lvState')), 3000);
  check('liveDone: says done at 100 %', /^Done/.test(await txt(page, '#lvState')) && (await txt(page, '#lvPct')) === '100%', await txt(page, '#lvState') + ' ' + await txt(page, '#lvPct'));
  const d2 = await page.evaluate(() => [__t.dist(), __t.tot()]);
  check('liveDone: the whole drawing is shown', Math.abs(d2[0] - d2[1]) < 1e-6, d2.join(' of '));
  check('liveDone: buttons hidden when finished', await page.$eval('#lvBtns', e => e.hidden), '');

  // stop needs two taps
  m.o.stream = 'no stream';
  await page.click('#plotSend');
  await until(page, async () => (await txt(page, '#sendState')) === 'Started on the plotter', 8000);
  m.o.processed = Math.round(size / 3);
  await until(page, async () => /^Drawing/.test(await txt(page, '#lvState')), 3000);
  const n0 = m.reqs.length;
  await page.click('#lvStop'); await page.waitForTimeout(300);
  check('liveStop: first tap only asks to confirm', !cmds({ reqs: m.reqs.slice(n0) }).some(x => /ABORT/.test(x)) && /again/i.test(await txt(page, '#lvStop')), await txt(page, '#lvStop'));
  await page.click('#lvStop');
  await until(page, async () => cmds(m).some(x => x === 'M84'), 3000);
  c = cmds({ reqs: m.reqs.slice(n0) }).filter(x => !/json/.test(x));
  check('liveStop: aborts, quick-stops, lifts the pen, motors off', JSON.stringify(c) === JSON.stringify(['[ESP701]action=ABORT', 'M410', 'M280 P0 S' + up, 'M84']), c.join(' , '));
  check('liveStop: says stopped', /^Stopped/.test(await txt(page, '#lvState')), await txt(page, '#lvState'));

  // error code from the stream
  await page.evaluate(() => __t.liveAttach()); m.o.stream = 'processing'; m.o.processed = 10;
  await until(page, async () => /^Drawing/.test(await txt(page, '#lvState')), 3000);
  m.o.code = 7;
  await until(page, async () => /error/.test(await txt(page, '#lvState')), 3000);
  check('liveError: shows the error code', (await txt(page, '#lvState')) === 'The plotter stopped with error 7.', await txt(page, '#lvState'));
  m.o.code = 0;

  // contact lost, then back
  m.o.stream = 'processing';
  await page.evaluate(() => __t.liveAttach());
  await until(page, async () => /^Drawing/.test(await txt(page, '#lvState')), 3000);
  await m.close();
  await until(page, async () => /Lost contact/.test(await txt(page, '#lvState')), 4000);
  check('liveLost: says contact was lost and keeps trying', (await txt(page, '#lvState')) === 'Lost contact with the plotter. Trying again…', await txt(page, '#lvState'));

  // opening Plot while a job runs picks it up
  m = await startMock({ stream: 'processing', total701: 1000, processed: 250 });
  await page.evaluate(h => { __t.liveReset(); __t.MK.host = h; __t.go('preview') }, '127.0.0.1:' + m.port);
  await page.evaluate(() => __t.go('plot'));
  await until(page, async () => (await txt(page, '#lvPct')) === '25%', 3000);
  check('liveAttach: opening Plot finds a running job', (await txt(page, '#lvPct')) === '25%' && await page.$eval('#live', e => !e.hidden), await txt(page, '#lvPct'));
  await m.close();
  await page.evaluate(() => __t.liveReset());
  check('no page errors', errors.length === 0, errors.join('; '));
  await browser.close(); finish();
})();
