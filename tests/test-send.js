const { openApp, check, finish } = require('./harness');
const { startMock } = require('./mock-esp3d');
const state = page => page.$eval('#sendState', e => e.textContent.trim()).catch(() => '(no #sendState)');
async function setHost(page, host) { await page.evaluate(h => { __t.MK.host = h }, host) }
async function waitState(page, re, ms) { const t0 = Date.now(); let s = ''; while (Date.now() - t0 < ms) { s = await state(page); if (re.test(s)) return { s, t: Date.now() - t0 }; await page.waitForTimeout(100) } return { s, t: Date.now() - t0 } }
const DONE = /Started on the plotter|refused|couldn't|Can't reach|still drawing|Not enough space|stopped the upload/;
async function send(page, opts) {
  const m = await startMock(opts); await setHost(page, '127.0.0.1:' + m.port);
  await page.evaluate(() => { document.getElementById('sendState').textContent = '' });
  await page.click('#plotSend').catch(() => {});
  const r = await waitState(page, DONE, 15000); await m.close();
  const cmds = m.reqs.filter(q => q.url.startsWith('/command')).map(q => decodeURIComponent(q.url.split('cmd=')[1] || ''));
  return { s: r.s, t: r.t, reqs: m.reqs, port: m.port, cmds, posted: m.reqs.some(q => q.method === 'POST'), started: cmds.some(c => c.startsWith('[ESP700]')) };
}
(async () => {
  const { browser, page, errors } = await openApp({ width: 1440, height: 900 });
  await page.evaluate(() => __t.go('plot')); await page.waitForTimeout(300);
  const label = await page.$eval('.pane[data-p=plot] .pfoot .primary', b => b.textContent.trim()).catch(() => '');
  check('plot: primary button reads "Send to plotter"', label === 'Send to plotter', label);

  let r = await send(page, {});
  check('sendHappy: ends on "Started on the plotter"', r.s === 'Started on the plotter', r.s);
  const up = r.reqs.find(q => q.method === 'POST');
  check('sendHappy: POST /files?path=/ carries drawing.gcode with Marlin G-code', !!up && /^\/files\?path=(%2F|\/)/.test(up.url) && up.body.includes('drawing.gcode') && up.body.includes('M280 P0'), up ? up.url : 'no POST');
  check('sendHappy: checks the stream, then storage, uploads, then starts [ESP700]/drawing.gcode',
    JSON.stringify(r.reqs.filter(q => q.method !== 'OPTIONS').map(q => q.method + ' ' + (q.url.startsWith('/command') ? decodeURIComponent(q.url.split('cmd=')[1]) : q.url.split('?')[0]))) ===
    JSON.stringify(['GET [ESP701]', 'GET /files', 'POST /files', 'GET [ESP700]/drawing.gcode']), r.reqs.map(q => q.method + ' ' + q.url).join(' | '));
  await page.evaluate(() => __t.invalidate());
  check('staleState: re-slicing clears the last send message', (await state(page)) === '', await state(page));
  await page.evaluate(() => __t.go('style')); await page.click('#doSlice'); await page.waitForTimeout(2500); await page.evaluate(() => __t.go('plot'));

  r = await send(page, { stream: 'processing' });
  check('sendBusy: refuses while a job is running', r.s === 'The plotter is still drawing. Send again when it has finished.', r.s);
  check('sendBusy: does not upload or start', !r.posted && !r.started, r.reqs.map(q => q.method + ' ' + q.url).join(' | '));

  r = await send(page, { used: '3.70 MB' });
  check('sendNoSpace: explains storage is too full', /^Not enough space on the plotter: the job is \d+\.\d MB and \d+\.\d MB is free\.$/.test(r.s), r.s);
  check('sendNoSpace: does not upload', !r.posted, '');
  r = await send(page, { used: '3.70 MB', files: [{ name: 'drawing.gcode', size: '2.00 MB', time: '' }] });
  check('sendNoSpace: the old drawing.gcode it replaces counts as free', r.s === 'Started on the plotter', r.s);

  r = await send(page, { upload: 'failed' });
  check('sendUploadFailed200: reports the failed save', r.s === "The plotter couldn't save the job: Upload failed.", r.s);
  check('sendUploadFailed200: does not start', !r.started, r.cmds.join(','));

  r = await send(page, { upload: 'reject' });
  check('sendRejectNoCors: unreadable rejection after the upload began is not blamed on Wi-Fi', r.s === 'The plotter stopped the upload. Check its storage, then try again.', r.s);
  check('sendRejectNoCors: does not start', !r.started, r.cmds.join(','));

  r = await send(page, { start: 'Streaming already in progress' });
  check('send700NotOk: an ESP700 answer other than "ok" is a failure', r.s === "The plotter couldn't start the job: Streaming already in progress.", r.s);

  await setHost(page, '127.0.0.1:' + r.port);
  await page.evaluate(() => { document.getElementById('sendState').textContent = '' }); await page.click('#plotSend').catch(() => {});
  let w = await waitState(page, /Can't reach/, 9000);
  check('sendUnreachable: message within 9 s', w.s === `Can't reach the plotter at 127.0.0.1:${r.port}. Check it's on the same Wi-Fi.`, w.s + ' after ' + w.t + ' ms');

  let m = await startMock({});
  const msgs = await page.evaluate(async (host) => { const out = []; const big = ('G1 X100.0 Y100.0\n').repeat(Math.ceil(3.6e6 / 17)).slice(0, 3.6e6); await __t.sendToPlotter(host, 'drawing.gcode', big, s => out.push(s)); return out }, '127.0.0.1:' + m.port);
  check('sendTooBig: refuses before uploading', msgs[msgs.length - 1] === "This job is too big for the plotter's storage (3.6 MB of 3.5 MB). Lower the detail.", msgs.join(' | '));
  check('sendTooBig: no request sent', m.reqs.length === 0, m.reqs.length + ' requests');

  await setHost(page, '127.0.0.1:' + m.port);
  await page.evaluate(() => __t.invalidate()); await page.click('#plotSend').catch(() => {});
  await page.waitForTimeout(500);
  check('sendNotSliced: asks to slice first', (await state(page)) === 'Slice something first', await state(page));
  check('sendNotSliced: no request sent', m.reqs.length === 0, m.reqs.length + ' requests');
  await m.close();
  check('no page errors', errors.length === 0, errors.join('; '));
  await browser.close(); finish();
})();
