// Test harness: opens a copy of the app with a test hook injected before the last "})();".
const fs = require('fs'), path = require('path');
const { chromium } = require('playwright');
const APP = path.join(__dirname, '..', 'app', 'Drawing-Robot.html');
const TMP = path.join(__dirname, '.tmp');
// Names the hook exposes. Later tasks append to this list, never rename.
const HOOK = ['program', 'marlin', 'G:function(){return G}', 'MK', 'MC', 'go', 'setTheme:theme', 'board:function(){return{sc:sc,VX:VX,VY:VY,dpr:dpr,W:W,H:H,px:ZPX,py:ZPY}}', 'pause:function(){playing=false;icon()}', 'invalidate', 'sendToPlotter',
  'PENS:function(){return PENS}', 'LIB:function(){return LIB}', 'RACK:function(){return RACK}', 'PTYPES', 'penSync', 'penSave', 'mixFor', 'hatch', 'spiral', 'penLook',
  'setPic:function(c){SRC[NSRC]={n:"Test",c:c};img=NSRC}', 'setStyle:function(m,c){mode=m;col=c;oc=0}', 'gen', 'det:function(){return det}', 'setImg:function(i){img=i}', 'hwSet:function(){return HW}', 'hwPages', 'sheet:function(){return[AW,AH]}', 'sharpLine', 'live:function(){return LV}', 'liveAttach:function(){liveAttach()}', 'liveReset:function(){liveHalt();LV=null;$("#live").hidden=true}', 'setLVMS:function(v){LVMS=v}', 'dist:function(){return dist}', 'tot:function(){return tot}', 'usbSend:function(ls){return usbSend(ls,null,function(){})}', 'outG'];

function buildCopy() {
  const s = fs.readFileSync(APP, 'utf8'), i = s.lastIndexOf('})();');
  const hook = 'window.__t={' + HOOK.map(h => h.includes(':') ? h : h + ':' + h).join(',') + '};';
  fs.mkdirSync(TMP, { recursive: true });
  const out = path.join(TMP, 'app-' + process.pid + '.html'); // its own copy, so tests can run side by side
  fs.writeFileSync(out, s.slice(0, i) + hook + s.slice(i));
  process.once('exit', () => fs.rmSync(out, { force: true }));
  return out;
}

async function openApp(viewport = { width: 1440, height: 900 }, opts = {}) {
  const browser = opts.browser || await chromium.launch();
  const ctx = await browser.newContext({ viewport, reducedMotion: opts.reducedMotion || 'no-preference' });
  const page = await ctx.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  if (opts.init) await page.addInitScript(opts.init);
  await page.goto('file://' + buildCopy());
  await page.waitForTimeout(opts.wait || 3500);
  return { browser, ctx, page, errors };
}

const results = [];
function check(name, ok, detail = '') { results.push({ name, ok: !!ok, detail }); console.log((ok ? 'PASS ' : 'FAIL ') + name + (ok || !detail ? '' : ' — ' + detail)); }
function finish() { const f = results.filter(r => !r.ok); console.log(`${results.length - f.length}/${results.length} passed`); process.exit(f.length ? 1 : 0); }

module.exports = { openApp, check, finish, HOOK };
