const { openApp, check, finish } = require('./harness');
const { startMock } = require('./mock-esp3d');
const state = page => page.$eval('#sendState', e => e.textContent.trim()).catch(() => '(no #sendState)');
async function setHost(page, host) { await page.evaluate(h => { __t.MK.host = h }, host) }
async function waitState(page, re, ms) { const t0 = Date.now(); let s = ''; while (Date.now() - t0 < ms) { s = await state(page); if (re.test(s)) return { s, t: Date.now() - t0 }; await page.waitForTimeout(100) } return { s, t: Date.now() - t0 } }
(async () => {
  const { browser, page, errors } = await openApp({ width: 1440, height: 900 });
  await page.evaluate(() => __t.go('plot')); await page.waitForTimeout(300);
  const label = await page.$eval('.pane[data-p=plot] .pfoot .primary', b => b.textContent.trim()).catch(() => '');
  check('plot: primary button reads "Send to plotter"', label === 'Send to plotter', label);

  // sendHappy
  let m = await startMock('ok'); await setHost(page, '127.0.0.1:' + m.port);
  await page.click('#plotSend').catch(() => {});
  let r = await waitState(page, /Started on the plotter/, 15000);
  check('sendHappy: ends on "Started on the plotter"', r.s === 'Started on the plotter', r.s);
  const up = m.reqs.find(q => q.method === 'POST'), cmd = m.reqs.find(q => q.method === 'GET');
  check('sendHappy: POST /files?path=/ carries drawing.gcode with Marlin G-code', !!up && /^\/files\?path=(%2F|\/)/.test(up.url) && up.body.includes('drawing.gcode') && up.body.includes('M280 P0'), up ? up.url : 'no POST');
  check('sendHappy: then starts it with [ESP700]/drawing.gcode', !!cmd && decodeURIComponent(cmd.url.split('cmd=')[1] || '') === '[ESP700]/drawing.gcode' && m.reqs.indexOf(cmd) > m.reqs.indexOf(up), cmd ? cmd.url : 'no GET');
  await m.close();

  // sendRejected (storage full)
  m = await startMock('full'); await setHost(page, '127.0.0.1:' + m.port);
  await page.click('#plotSend').catch(() => {});
  r = await waitState(page, /refused/, 15000);
  check('sendRejected: explains the plotter refused the upload', r.s === 'The plotter refused the upload: Upload rejected.', r.s);
  check('sendRejected: does not start a job', !m.reqs.some(q => q.method === 'GET'), JSON.stringify(m.reqs.map(q => q.method)));
  const port = m.port; await m.close();

  // sendUnreachable
  await setHost(page, '127.0.0.1:' + port);
  await page.click('#plotSend').catch(() => {});
  r = await waitState(page, /Can't reach/, 9000);
  check('sendUnreachable: message within 9 s', r.s === `Can't reach the plotter at 127.0.0.1:${port}. Check it's on the same Wi-Fi.`, r.s + ' after ' + r.t + ' ms');

  // sendTooBig
  m = await startMock('ok');
  const msgs = await page.evaluate(async (host) => { const out = []; const big = ('G1 X100.0 Y100.0\n').repeat(Math.ceil(3.6e6 / 17)).slice(0, 3.6e6); await __t.sendToPlotter(host, 'drawing.gcode', big, s => out.push(s)); return out }, '127.0.0.1:' + m.port);
  check('sendTooBig: refuses before uploading', msgs[msgs.length - 1] === "This job is too big for the plotter's storage (3.6 MB of 3.5 MB). Lower the detail.", msgs.join(' | '));
  check('sendTooBig: no request sent', m.reqs.length === 0, m.reqs.length + ' requests');

  // sendNotSliced
  await setHost(page, '127.0.0.1:' + m.port);
  await page.evaluate(() => __t.invalidate()); await page.click('#plotSend').catch(() => {});
  await page.waitForTimeout(500);
  check('sendNotSliced: asks to slice first', (await state(page)) === 'Slice something first', await state(page));
  check('sendNotSliced: no request sent', m.reqs.length === 0, m.reqs.length + ' requests');
  await m.close();
  check('no page errors', errors.length === 0, errors.join('; '));
  await browser.close(); finish();
})();
