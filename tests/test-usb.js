// USB: the Plot step streams the job to Marlin over Web Serial (115200), counting "ok"s, at most 4 lines in flight
const { openApp, check, finish } = require('./harness');
// a fake serial port that answers every line with "ok" after __ser.delay ms, like Marlin over USB
function fakeSerial() {
  window.__ser = { lines: [], max: 0, delay: 4, busy: false, cancel: false, requested: 0, baud: 0 };
  let pend = 0;
  class Port {
    getInfo() { return { usbVendorId: 0x0483, usbProductId: 0x5740 } }
    async open(o) {
      if (__ser.busy) throw new DOMException('Failed to open serial port.', 'InvalidStateError');
      __ser.baud = o.baudRate; let ctrl; const enc = new TextEncoder(), dec = new TextDecoder(); let buf = '';
      this.readable = new ReadableStream({ start(c) { ctrl = c } });
      this.writable = new WritableStream({ write(ch) {
        buf += dec.decode(ch); let i;
        while ((i = buf.indexOf('\n')) >= 0) {
          const l = buf.slice(0, i); buf = buf.slice(i + 1); __ser.lines.push(l); pend++; __ser.max = Math.max(__ser.max, pend);
          setTimeout(() => { pend--; try { ctrl.enqueue(enc.encode('ok\n')) } catch (e) {} }, __ser.delay);
        }
      } });
      __ser.open = true;
    }
    async close() { __ser.open = false }
  }
  const port = new Port();
  Object.defineProperty(navigator, 'serial', { value: {
    async getPorts() { return __ser.granted ? [port] : [] },
    async requestPort() { __ser.requested++; if (__ser.cancel) throw new DOMException('No port selected by the user.', 'NotFoundError'); __ser.granted = true; return port }
  }, configurable: true });
}
const txt = (page, sel) => page.$eval(sel, e => e.textContent.trim()).catch(() => '(missing ' + sel + ')');
async function until(page, fn, ms) { const t0 = Date.now(); let v; while (Date.now() - t0 < ms) { v = await fn(); if (v) return v; await page.waitForTimeout(60) } return v }
const ser = page => page.evaluate(() => ({ lines: __ser.lines.slice(), max: __ser.max, baud: __ser.baud, open: __ser.open, requested: __ser.requested }));
(async () => {
  const { browser, page, errors } = await openApp({ width: 1440, height: 900 }, { init: fakeSerial });

  // the setting
  await page.evaluate(() => __t.go('settings')); await page.waitForTimeout(300);
  const seg = await page.$$eval('#setl .seg button', bs => bs.map(b => b.textContent.trim())).catch(() => []);
  check('usbSetting: a Wi-Fi / USB choice in Settings', seg.includes('Wi-Fi') && seg.includes('USB cable'), seg.join(','));
  await page.evaluate(() => { __t.MK.link = 'usb'; document.getElementById('scrim').click() }); await page.waitForTimeout(400);

  // a short job runs to the end
  await page.evaluate(() => { __ser.granted = false; __ser.cancel = true });
  await page.evaluate(() => __t.go('plot')); await page.waitForTimeout(300);
  await page.click('#plotSend');
  await until(page, async () => /port/.test(await txt(page, '#sendState')), 3000);
  check('usbCancel: closing the port picker explains what to do', (await txt(page, '#sendState')) === 'No port chosen. Tap Send to plotter and pick the plotter (for example COM5).', await txt(page, '#sendState'));
  await page.evaluate(() => { __ser.cancel = false });

  const short = ['G21 ; mm', '', '; just a comment', 'G90', 'G0 X1 Y1', 'G1 X2 Y2', 'M280 P0 S30', 'G1 X3 Y3'];
  await page.evaluate(ls => __t.usbSend(ls), short);
  await until(page, async () => /^Done/.test(await txt(page, '#lvState')), 4000);
  await until(page, async () => !(await ser(page)).open, 2000); // the port closes just after Done shows
  let s = await ser(page);
  check('usbShort: sends only the commands, comments stripped, in order', JSON.stringify(s.lines) === JSON.stringify(['G21', 'G90', 'G0 X1 Y1', 'G1 X2 Y2', 'M280 P0 S30', 'G1 X3 Y3']), s.lines.join(' | '));
  check('usbShort: opens the port at 115200', s.baud === 115200, s.baud);
  check('usbShort: done at 100 % and the port is closed', (await txt(page, '#lvPct')) === '100%' && !s.open, (await txt(page, '#lvPct')) + ' open=' + s.open);

  // the real job from the Send button
  await page.evaluate(() => { __ser.lines = []; __ser.max = 0; __ser.delay = 6 });
  await page.click('#plotSend');
  await until(page, async () => (await ser(page)).lines.length > 300, 6000);
  s = await ser(page);
  check('usbSend: the Send button streams the job over USB', s.lines.length > 300 && s.lines[0] === 'G21', s.lines.length + ' lines, first ' + s.lines[0]);
  check('usbSend: never more than 4 lines waiting for "ok"', s.max <= 4 && s.max >= 2, 'max ' + s.max);
  check('usbSend: monitor shows it drawing', /^Drawing/.test(await txt(page, '#lvState')) && !(await page.$eval('#live', e => e.hidden)), await txt(page, '#lvState'));
  check('usbSend: status says to keep the page open', /keep this page open/i.test(await txt(page, '#sendState')), await txt(page, '#sendState'));

  // pause: stop feeding, lift the pen, servo off
  const up = await page.evaluate(() => __t.MK.up), dn = await page.evaluate(() => __t.MK.dn);
  await page.click('#lvPause'); await page.waitForTimeout(400);
  s = await ser(page); const n1 = s.lines.length; await page.waitForTimeout(400); const n2 = (await ser(page)).lines.length;
  const tail = s.lines.slice(-4);
  check('usbPause: lifts the pen and switches the servo off', JSON.stringify(tail.slice(0, 2)) === JSON.stringify(['M400', 'M280 P0 S' + up]) && /^G4 P/.test(tail[2]) && tail[3] === 'M280 P0 S-1', tail.join(' | '));
  check('usbPause: nothing more is sent while paused', n2 === n1, n1 + ' -> ' + n2);
  const down = await page.evaluate(() => __t.live().down);
  await page.click('#lvPause');
  await until(page, async () => (await ser(page)).lines.length > n2 + 20, 3000);
  s = await ser(page); const r = s.lines.slice(n2, n2 + 3);
  check('usbResume: lowers the pen if it was down, then carries on', down ? r[0] === 'M280 P0 S' + dn && /^G4 P/.test(r[1]) && r[2] === 'M280 P0 S-1' : !/^M280/.test(r[0]), 'down=' + down + ': ' + r.join(' | '));

  // stop
  await page.click('#lvStop'); await page.click('#lvStop'); await page.waitForTimeout(500);
  s = await ser(page); const n3 = s.lines.length; await page.waitForTimeout(400);
  const t3 = s.lines.slice(-3);
  check('usbStop: quick-stops, lifts the pen, motors off', JSON.stringify(t3) === JSON.stringify(['M410', 'M280 P0 S' + up, 'M84']), t3.join(' | '));
  check('usbStop: nothing sent after, port closed', (await ser(page)).lines.length === n3 && !(await ser(page)).open, '');
  check('usbStop: says stopped', /^Stopped/.test(await txt(page, '#lvState')), await txt(page, '#lvState'));

  // port in use
  await page.evaluate(() => { __ser.busy = true; document.getElementById('sendState').textContent = '' });
  await page.click('#plotSend');
  await until(page, async () => /busy/.test(await txt(page, '#sendState')), 3000);
  check('usbBusy: explains another program has the port', (await txt(page, '#sendState')) === 'The USB port is busy. Close Pronterface or any other program using it, then try again.', await txt(page, '#sendState'));
  check('usbRemembers: the port picker is not shown again once chosen', (await ser(page)).requested === 2, (await ser(page)).requested + ' requests (1 cancelled + 1 chosen)');

  // no Web Serial
  await page.evaluate(() => { Object.defineProperty(navigator, 'serial', { value: undefined, configurable: true }); document.getElementById('sendState').textContent = '' });
  await page.click('#plotSend');
  await until(page, async () => /Chrome/.test(await txt(page, '#sendState')), 2000);
  check('usbNoSerial: says which browsers can do it', (await txt(page, '#sendState')) === 'Sending over USB needs Chrome or Edge on a computer.', await txt(page, '#sendState'));
  check('no page errors', errors.length === 0, errors.join('; '));
  await browser.close(); finish();
})();
