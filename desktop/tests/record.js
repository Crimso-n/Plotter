// Records what the web page does (the pixels each style reads and the lines it makes), so the Python code can be compared with it.
// Run after a change to the page that the Windows program should follow:  node desktop/tests/record.js [name ...]
const fs = require('fs'), os = require('os'), path = require('path'), zlib = require('zlib');
const { chromium } = require('playwright');
const { HOOK } = require('../../tests/harness.js');
const APP = path.join(__dirname, '..', '..', 'app', 'Drawing-Robot.html'), OUT = path.join(__dirname, 'fixtures');
const SAMPLES = path.join(__dirname, '..', 'drawing_robot', 'assets', 'samples');
const EXTRA = ['levels', 'cells', 'inkMask', 'thinB', 'lineArt', 'notesArt', 'contour', 'toM', 'regions', 'grid', 'setSheet', 'liveMap', 'slotY', 'laneX', 'est', 'docxText', 'hwGlyph', 'hwFont',
  'M:function(){return M}', 'SRC:function(){return SRC}', 'PAP', 'RK', 'HWD', 'ORDER',
  'opts:function(o){for(var k in o){if(k==="fit")FIT=o.fit;if(k==="con")CON=o.con;if(k==="ink")INK=o.ink;if(k==="edg")EDG=o.edg;if(k==="oc")oc=o.oc;if(k==="sp")sp=o.sp;if(k==="mode")mode=o.mode;if(k==="col")col=o.col;if(k==="det")det[kk()]=o.det;if(k==="img")img=o.img;if(k==="src")src=o.src}}',
  'on:function(a){a.forEach(function(v,i){ON[i]=v})}', 'shapes:function(s){if(s)SH=s;return SH}', 'djobs', 'gen3d', 'genMap', 'MESH:function(){return MESH}', 'MAPS:function(){return MAPS}', 'mesh', 'parseSTL', 'parseOBJ', 'parseRoute', 'mapObj', 'view', 'autoStep',
  'src3:function(o){for(var k in o){if(k==="m3")m3=o.m3;if(k==="sty3")sty3=o.sty3;if(k==="L3")L3=o.L3;if(k==="SP3")SP3=o.SP3;if(k==="AX3")AX3=o.AX3;if(k==="AMP3")AMP3=o.AMP3;if(k==="ST3")ST3=o.ST3;if(k==="pB")pB=o.pB;if(k==="p3")p3=o.p3}}',
  'srcM:function(o){for(var k in o){if(k==="msel")msel=o.msel;if(k==="MM")MM=o.MM;if(k==="MST")MST=o.MST;if(k==="MWT")MWT=o.MWT;if(k==="MGAP")MGAP=o.MGAP;if(k==="MHT")MHT=o.MHT;if(k==="MTL")MTL=o.MTL}}'];
const save = (name, obj) => { const b = zlib.gzipSync(JSON.stringify(obj), { level: 9 }); fs.writeFileSync(path.join(OUT, name + '.json.gz'), b); console.log(name.padEnd(12), (b.length / 1024).toFixed(0) + ' kB') };

(async () => {
  const only = process.argv.slice(2), want = n => !only.length || only.includes(n);
  let s = fs.readFileSync(APP, 'utf8'); const i = s.lastIndexOf('})();');
  s = s.slice(0, i) + 'window.__t={' + HOOK.concat(EXTRA).map(h => h.includes(':') ? h : h + ':' + h).join(',') + '};' + s.slice(i);
  const c0 = 'function cells(nx,ny){'; if (s.split(c0).length !== 2) throw new Error('cells() not found');
  s = s.replace(c0, 'function cells(nx,ny){var r=cells0(nx,ny);if(window.__rec)window.__rec.push([nx,ny,window.rgb(r)]);return r}function cells0(nx,ny){');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'page-')), file = path.join(dir, 'page.html'); fs.writeFileSync(file, s);
  const browser = await chromium.launch(), page = await (await browser.newContext({ viewport: { width: 1280, height: 800 } })).newPage();
  page.on('pageerror', e => { console.log('page error', e.message); process.exitCode = 1 });
  await page.addInitScript(() => {
    window.b64 = u => { let r = ''; for (let i = 0; i < u.length; i += 32768) r += String.fromCharCode.apply(null, u.subarray(i, i + 32768)); return btoa(r) };
    window.rgb = d => { const o = new Uint8Array(d.length / 4 * 3); for (let i = 0, j = 0; i < d.length; i += 4) { o[j++] = d[i]; o[j++] = d[i + 1]; o[j++] = d[i + 2] } return b64(o) };
    // lines: number of points of each, then all coordinates in micrometres, each as the step from the point before (packs smaller)
    window.enc = L => { const v = []; let px = 0, py = 0; L.forEach(l => l.forEach(p => { const x = Math.round(p[0] * 1000), y = Math.round(p[1] * 1000); v.push(x - px, y - py); px = x; py = y })); return { n: L.map(l => l.length), p: b64(new Uint8Array(Int32Array.from(v).buffer)) } };
    window.recorded = f => { window.__rec = []; const r = f(), c = window.__rec; window.__rec = null; return [r, c] };
  });
  await page.goto('file://' + file); await page.waitForTimeout(1200);
  await page.evaluate(() => { __t.pause(); __t.penSync() });

  if (want('samples')) { // the sample pictures themselves
    fs.mkdirSync(SAMPLES, { recursive: true });
    const L = await page.evaluate(() => __t.SRC().slice(0, 8).map(q => [q.n, q.c.toDataURL('image/png')]));
    for (const [n, u] of L) fs.writeFileSync(path.join(SAMPLES, n.toLowerCase() + '.png'), Buffer.from(u.split(',')[1], 'base64'));
    console.log('samples', L.length);
  }
  if (want('basics')) save('basics', await page.evaluate(() => {
    const t = __t, R = {}, P = t.PENS(); let sd = 7; const rnd = () => (sd = (sd * 16807) % 2147483647) / 2147483647;
    const cols = []; for (let i = 0; i < 200; i++) cols.push([0, 0, 0].map(() => Math.floor(rnd() * 256))); cols.push([0, 0, 0], [255, 255, 255], [250, 20, 20]);
    const racks = [{ lib: null, on: [1, 1, 1, 1] }, { lib: null, on: [1, 0, 1, 0] }, { lib: [['#d02020', 1, .85], ['#26262b', .35, .4], ['#12a8c9', .4, .95], ['#e8a020', 1.2, .65]], on: [1, 1, 1, 1] }];
    R.mix = racks.map(r => { t.penSync(); P.forEach((p, i) => { p.on = r.on[i]; if (r.lib) { p.c = r.lib[i][0]; p.w = r.lib[i][1]; p.s = r.lib[i][2] } }); return { rack: P.map(p => [p.c, p.w, p.s, p.on]), out: cols.map(c => t.mixFor(c[0], c[1], c[2])) } });
    R.cols = cols; t.penSync();
    R.bed = []; for (const sz of ['A3', 'A4', 'A5', 'A6']) for (const port of [false, true]) for (const turn of ['cw', 'ccw']) { t.PAP.sz = sz; t.PAP.port = port; t.PAP.turn = turn; t.setSheet(); R.bed.push({ sz, port, turn, sheet: t.sheet(), out: [[0, 0], [10, 20], [33.3, 99.9]].map(p => t.toM(p[0], p[1])) }) }
    t.PAP.sz = 'A3'; t.PAP.port = false; t.PAP.turn = 'cw'; t.setSheet(); R.slots = [0, 1, 2, 3].map(t.slotY); R.lane = t.laneX();
    R.levels = []; for (const im of [0, 3, 7]) { t.opts({ con: 0, img: im }); const raw = t.cells(48, 34); for (const con of [.5, 1, 1.5]) { t.opts({ con }); const d = new Uint8ClampedArray(raw); t.levels(d); R.levels.push({ con, raw: rgb(raw), out: rgb(d) }) } }
    t.opts({ con: 1 }); return R;
  }));
  if (want('styles')) save('styles', await page.evaluate(() => {
    const t = __t, R = [], base = { fit: false, con: 1, ink: 1, edg: 0, oc: 0, sp: 3, col: 1, img: 3 };
    const add = (name, o, port) => { t.PAP.port = !!port; t.setSheet(); t.penSync(); t.opts(Object.assign({}, base, o)); if (o.det) t.opts({ det: o.det }); const [J, c] = recorded(() => t.gen()); R.push({ name, o: Object.assign({}, base, o), port: !!port, sheet: t.sheet(), cells: c, jobs: [0, 1, 2, 3].map(q => enc(J[q])) }) };
    add('pixel all', { mode: 'pixel', det: 18 }); add('pixel one', { mode: 'pixel', col: 0, det: 18 }); add('pixel ink', { mode: 'pixel', det: 14, ink: 1.5, img: 6 });
    add('circles all', { mode: 'circles', det: 14, img: 6 }); add('circles one', { mode: 'circles', col: 0, det: 24, img: 7 }); add('circles portrait', { mode: 'circles', det: 10, img: 2 }, true);
    add('contour one', { mode: 'contour', col: 0, det: 70 }); add('contour one sunset', { mode: 'contour', col: 0, det: 60, img: 0 });
    add('contour all', { mode: 'contour', det: 72 }); add('contour own colours', { mode: 'contour', det: 40, oc: 1, img: 2 }); add('contour edges', { mode: 'contour', det: 48, edg: 1 });
    t.PAP.port = false; t.setSheet(); return R;
  }));
  if (want('poster')) save('poster', await page.evaluate(() => { const t = __t; t.penSync(); t.opts({ fit: false, con: 1, img: 3 }); return { cells: ['cells', 240, 170].slice(1).concat([rgb(t.cells(240, 170))]) } }));
  if (want('ink')) save('ink', await page.evaluate(() => {
    const t = __t, R = {}; t.penSync(); t.opts({ fit: false, con: 1, img: 4, col: 1, mode: 'line' }); const bits = a => b64(Uint8Array.from(a));
    R.sw = t.SRC()[4].c.width; let [L, c] = recorded(() => t.lineArt(300)); R.line = { n: 300, cells: c, out: enc(L) };
    const m = t.inkMask(200, 141); [L, c] = recorded(() => t.cells(200, 141)); R.mask = { cells: c, out: bits(m), thin: bits(t.thinB(m.slice(), 200, 141)), thin1: bits(t.thinB(m.slice(), 200, 141, 1)) };
    const ms = t.inkMask(200, 141, 4); R.smooth = bits(ms); return R;
  }));
  if (want('notes')) save('notes', await page.evaluate(() => {
    const t = __t, g0 = CanvasRenderingContext2D.prototype.getImageData, rec = []; t.penSync(); t.opts({ con: 1, img: 5, mode: 'notes' }); const S = t.SRC()[5].c;
    CanvasRenderingContext2D.prototype.getImageData = function (x, y, w, h) { const d = g0.call(this, x, y, w, h); rec.push([w, h, rgb(d.data)]); return d };
    const L = t.notesArt(800); CanvasRenderingContext2D.prototype.getImageData = g0; return { n: 800, size: [S.width, S.height], reads: rec, out: enc(L) };
  }));
  if (want('hand')) {
    const HWD = await page.evaluate(() => __t.HWD), A = path.join(__dirname, '..', 'drawing_robot', 'assets', 'hand'); fs.mkdirSync(A, { recursive: true });
    for (const k of Object.keys(HWD)) fs.writeFileSync(path.join(A, k + '.txt'), HWD[k].split('\u0001').join('\n') + '\n');
    save('hand', await page.evaluate(() => {
      const t = __t, HW = t.hwSet(), keep = Object.assign({}, HW), R = [];
      const T = ['# Lab notes\nThe quick brown fox jumps over the lazy dog, 12.5 mm at 40 °C.\n\n1. First point that is long enough to wrap onto the next line of the page\n2. Second\n- a bullet with č š ž ć đ and Č Š Ž Ć Đ\n- „quotes“ and … dots', 'Dober dan!\nVse je v redu.\t(ok)'];
      for (const o of [{ font: 'print', size: 6, mess: .5, gap: 2, seed: 1 }, { font: 'cursive', size: 11, mess: .5, gap: 1.6, seed: 1 }, { font: 'print', size: 15, mess: 1, gap: 1.4, seed: 9 }, { font: 'cursive', size: 4, mess: 0, gap: 3, seed: 2 }]) for (const text of T) { Object.assign(HW, o); const P = t.hwPages(text); R.push({ o, text, sheet: t.sheet(), pages: P.map(enc), lines: P.map(p => p.map(l => l.lineNo)) }) }
      Object.assign(HW, keep); return R;
    }));
  }
  if (want('gcode')) save('gcode', await page.evaluate(() => {
    const t = __t, R = []; const mk = Object.assign({}, t.MK), mc = Object.assign({}, t.MC);
    const run = (name, o, port, set) => { t.PAP.port = !!port; t.PAP.sz = (set || {}).sz || 'A3'; t.PAP.turn = (set || {}).turn || 'cw'; t.setSheet(); Object.assign(t.MK, mk, (set || {}).mk); Object.assign(t.MC, mc, (set || {}).mc); t.penSync(); t.opts(Object.assign({ fit: false, con: 1, ink: 1, edg: 0, oc: 0, sp: 3, col: 1, img: 3 }, o)); if (o.det) t.opts({ det: o.det });
      const J = t.gen(); t.program(J); const src = [], ls = t.marlin(t.G(), src); R.push({ name, sz: t.PAP.sz, port: t.PAP.port, turn: t.PAP.turn, mk: Object.assign({}, t.MK), mc: Object.assign({}, t.MC), jobs: [0, 1, 2, 3].map(q => enc(J[q])), out: ls.join('\n'), est: t.est() }) };
    run('poster', { mode: 'contour', det: 32 }); run('one pen', { mode: 'pixel', col: 0, det: 14 }); run('a5 portrait', { mode: 'circles', det: 10, img: 2 }, true, { sz: 'A5', turn: 'ccw', mk: { up: 95, dn: 40, wait: 200, trav: 90, swap: 10 }, mc: { feed: 30, acc: 500 } });
    Object.assign(t.MK, mk); Object.assign(t.MC, mc); t.PAP.port = false; t.PAP.sz = 'A3'; t.PAP.turn = 'cw'; t.setSheet(); return R;
  }));
  if (want('models')) save('models', await page.evaluate(() => {
    const t = __t, R = [], M = t.MESH(), base = { m3: 0, sty3: 'layers', L3: 24, SP3: 1.8, AX3: 2, AMP3: 24, ST3: false, pB: -1, p3: 3 }; t.penSync(); t.opts({ src: '3d' });
    const add = (o, turn, port) => { t.PAP.port = !!port; t.setSheet(); o = Object.assign({}, base, o); t.src3(o); const m = M[o.m3], was = m.r; if (turn) m.r = turn; const J = t.gen(); R.push({ o, turn: m.r, port: !!port, jobs: [0, 1, 2, 3].map(q => enc(J[q])) }); m.r = was };
    for (const m3 of [0, 1, 2]) { add({ m3 }); add({ m3, ST3: true }) }
    add({ m3: 1, ST3: true, pB: 0, L3: 40, AX3: 0, p3: 1 }, [-30, 20, 65]); add({ m3: 2, L3: 60, AX3: 1, ST3: true }, [-80, 10, 200], true);
    add({ m3: 0, sty3: 'relief' }); add({ m3: 1, sty3: 'relief', SP3: 2.5, AMP3: 40 }, [-40, 15, 30]); add({ m3: 2, sty3: 'moire', SP3: 3 }); add({ m3: 1, sty3: 'moire', SP3: 2.2, AMP3: 12 }, null, true);
    t.PAP.port = false; t.setSheet(); t.opts({ src: 'img' }); return R;
  }));
  if (want('maps')) save('maps', await page.evaluate(() => {
    const t = __t, R = [], base = { msel: 0, MM: 'topo', MWT: .8, MGAP: 1, MHT: 18, MTL: 45 }; t.penSync(); t.opts({ src: 'map' });
    const run = (name, o, more) => { o = Object.assign({}, base, o); const m = t.MAPS()[o.msel]; o.MST = o.MST || t.autoStep(m); t.srcM(o); const J = t.gen(); R.push(Object.assign({ name, o, sheet: t.sheet(), size: t.PAP.sz, port: t.PAP.port, low: m.zmin, high: m.zmax, note: m.note, jobs: [0, 1, 2, 3].map(q => enc(J[q])) }, more)) };
    run('run', {}); run('run', { MM: '3d' }); run('climb', { msel: 1 }); run('climb', { msel: 1, MM: '3d', MTL: 30, MHT: 34, MWT: 1.6, MGAP: 0 });
    const route = []; for (let i = 0; i < 700; i++) { const a = i / 90; route.push([14.5 + .02 * Math.cos(a) * (1 + i / 900), 46.05 + .012 * Math.sin(a * 1.3), 320 + 90 * Math.sin(a / 2) + i / 8]) }
    const files = [['heights', route, null], ['flat', route.map(p => [p[0], p[1], 0]), null]], g0 = CanvasRenderingContext2D.prototype.getImageData; let read = null;
    CanvasRenderingContext2D.prototype.getImageData = function (x, y, w, h) { const d = g0.call(this, x, y, w, h); read = [w, h, rgb(d.data)]; return d };
    files.push(['picture', null, t.SRC()[7].c], ['both', route, t.SRC()[7].c]);
    for (const [name, pts, hm] of files) { read = null; t.MAPS()[2] = t.mapObj('Your data', pts, hm); run(name, { msel: 2 }, { route: name === 'flat' || name === 'picture' ? null : pts, read: hm ? read : null }) }
    CanvasRenderingContext2D.prototype.getImageData = g0; t.MAPS().length = 2; t.srcM({ msel: 0 }); t.opts({ src: 'img' }); return R;
  }));
  if (want('shapes')) save('shapes', await page.evaluate(() => {
    const t = __t, keep = JSON.stringify(t.shapes()), R = []; t.penSync();
    const p = (n, o) => Object.assign({ m: 'step', n, dx: 0, dy: 0, dr: 0, ds: 0, dw: 0, dc: [0, 0, 0, 0] }, o), s = o => Object.assign({ x: 200, y: 140, s: 60, r: 0, w: .8, sd: 6, c: [0, 0, 0, 100] }, o);
    const sets = { start: JSON.parse(keep), solid: [s({ t: 'circle', p: p(3, { m: 'same', dx: 20, dy: 5, ds: 9 }) }), s({ t: 'square', x: 90, r: 20, w: 2, c: [0, 100, 0, 0], p: p(1) }), s({ t: 'line', y: 60, s: 150, r: 200, w: 1.2, p: p(5, { dy: 7, dr: 3 }) })],
      mixed: [s({ t: 'ngon', sd: 5, s: 80, c: [30, 0, 80, 10], w: 1, p: p(9, { dx: 6, dy: -4, dr: 7, ds: -6, dw: .1, dc: [8, 3, -9, 0] }) }), s({ t: 'circle', x: 330, y: 200, s: 90, c: [2, 97, 50, 0], w: .45, p: p(4, { ds: -30 }) }), s({ t: 'line', x: 60, y: 60, s: 70, r: 45, c: [60, 0, 0, 0], p: p(1) })] };
    for (const name in sets) { t.shapes(sets[name]); const J = t.djobs(); R.push({ name, shapes: sets[name], sheet: t.sheet(), jobs: [0, 1, 2, 3].map(q => enc(J[q])) }) }
    t.shapes(JSON.parse(keep)); return R;
  }));
  await browser.close(); fs.rmSync(dir, { recursive: true, force: true });
})().catch(e => { console.error(e); process.exit(1) });
