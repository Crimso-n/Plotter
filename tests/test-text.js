// Text source: Word (.docx) or .txt files and typed text, written out in a single-stroke handwriting font with natural variation.
const fs = require('fs'), path = require('path'), zlib = require('zlib');
const { openApp, check, finish } = require('./harness');
const TMP = path.join(__dirname, '.tmp');

// minimal zip writer (deflate) so the test can build real .docx files
function zip(files) {
  const parts = [], cen = []; let off = 0;
  for (const [name, text] of Object.entries(files)) {
    const raw = Buffer.from(text, 'utf8'), data = zlib.deflateRawSync(raw), crc = zlib.crc32(raw), nm = Buffer.from(name);
    const lh = Buffer.alloc(30); lh.writeUInt32LE(0x04034b50, 0); lh.writeUInt16LE(20, 4); lh.writeUInt16LE(0x800, 6); lh.writeUInt16LE(8, 8); lh.writeUInt32LE(crc, 14); lh.writeUInt32LE(data.length, 18); lh.writeUInt32LE(raw.length, 22); lh.writeUInt16LE(nm.length, 26);
    const ch = Buffer.alloc(46); ch.writeUInt32LE(0x02014b50, 0); ch.writeUInt16LE(20, 4); ch.writeUInt16LE(20, 6); ch.writeUInt16LE(0x800, 8); ch.writeUInt16LE(8, 10); ch.writeUInt32LE(crc, 16); ch.writeUInt32LE(data.length, 20); ch.writeUInt32LE(raw.length, 24); ch.writeUInt16LE(nm.length, 28); ch.writeUInt32LE(off, 42);
    parts.push(lh, nm, data); cen.push(ch, nm); off += 30 + nm.length + data.length;
  }
  const cd = Buffer.concat(cen), end = Buffer.alloc(22); end.writeUInt32LE(0x06054b50, 0); end.writeUInt16LE(cen.length / 2, 8); end.writeUInt16LE(cen.length / 2, 10); end.writeUInt32LE(cd.length, 12); end.writeUInt32LE(off, 16);
  return Buffer.concat([...parts, cd, end]);
}
const W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"';
const p = (t, extra = '') => `<w:p>${extra}<w:r><w:t xml:space="preserve">${t}</w:t></w:r></w:p>`;
const docx = zip({
  '[Content_Types].xml': '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>',
  'word/styles.xml': `<?xml version="1.0"?><w:styles ${W}><w:style w:type="paragraph" w:styleId="Naslov1"><w:name w:val="heading 1"/></w:style></w:styles>`,
  'word/numbering.xml': `<?xml version="1.0"?><w:numbering ${W}><w:abstractNum w:abstractNumId="0"><w:lvl w:ilvl="0"><w:numFmt w:val="decimal"/><w:lvlText w:val="%1."/></w:lvl></w:abstractNum><w:abstractNum w:abstractNumId="1"><w:lvl w:ilvl="0"><w:numFmt w:val="bullet"/><w:lvlText w:val="•"/></w:lvl></w:abstractNum><w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num><w:num w:numId="2"><w:abstractNumId w:val="1"/></w:num></w:numbering>`,
  'word/document.xml': `<?xml version="1.0"?><w:document ${W}><w:body>` +
    p('Slovenščina', '<w:pPr><w:pStyle w:val="Naslov1"/></w:pPr>') +
    `<w:p><w:r><w:t>Šola čaka </w:t></w:r><w:r><w:rPr><w:b/></w:rPr><w:t>žabe</w:t></w:r><w:r><w:tab/><w:t>ć đ Ž</w:t></w:r></w:p>` +
    p('Prvi', '<w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr></w:pPr>') + p('Drugi', '<w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr></w:pPr>') +
    p('Alineja', '<w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="2"/></w:numPr></w:pPr>') +
    `</w:body></w:document>`,
});
fs.mkdirSync(TMP, { recursive: true });
const F = { docx: path.join(TMP, 'zapiski.docx'), txt: path.join(TMP, 'zapiski.txt'), bad: path.join(TMP, 'pokvarjeno.docx') };
fs.writeFileSync(F.docx, docx); fs.writeFileSync(F.txt, 'Kratek zapis\nže dve vrstici'); fs.writeFileSync(F.bad, 'not a zip at all');

(async () => {
  const { browser, page, errors } = await openApp({ width: 1440, height: 900 });
  const hasSrc = await page.evaluate(() => !!document.querySelector('#src button[data-v="text"]'));
  check('textSource: the Image step has a Text source', hasSrc, '');
  if (!hasSrc) { await browser.close(); finish(); return }
  await page.click('#src button[data-v="text"]'); await page.waitForTimeout(200);
  await page.setInputFiles('#fileIn', F.docx); await page.waitForTimeout(800);
  const t = await page.evaluate(() => document.querySelector('#txtIn').value);
  check('textDocx: a Word file is read (heading, Slovene letters, numbered and bulleted lists)', /^# Slovenščina\n/.test(t) && t.includes('Šola čaka žabe') && t.includes('ć đ Ž') && t.includes('1. Prvi') && t.includes('2. Drugi') && /- Alineja/.test(t), JSON.stringify(t));
  const lay = await page.evaluate(() => { const s = __t.hwSet(); s.mess = .5; const L = __t.hwPages('# Naslov\nbesedilo', 0)[0], ys = pl => pl.map(q => q[1]);
    const head = L.filter(pl => pl.lineNo === 0), body = L.filter(pl => pl.lineNo === 1), h = a => Math.max(...a.flatMap(ys)) - Math.min(...a.flatMap(ys));
    return { hh: h(head), bh: h(body), n: L.length } });
  check('textHeading: a heading is written bigger than the text', lay.hh > lay.bh * 1.2, JSON.stringify(lay));
  const car = await page.evaluate(() => { __t.hwSet().mess = 0; const n = s => __t.hwPages(s, 0)[0].length; return [n('c'), n('č'), n('s'), n('š'), n('z'), n('ž'), n('d'), n('đ'), n('C'), n('Č')] });
  check('textCaron: č š ž đ Č get their marks', car[1] > car[0] && car[3] > car[2] && car[5] > car[4] && car[7] > car[6] && car[9] > car[8], JSON.stringify(car));
  const mess = await page.evaluate(() => { const s = __t.hwSet(), shape = m => { s.mess = m; const L = __t.hwPages('aaaa', 0)[0]; const n = L.length / 4, g = k => L.slice(k * n, k * n + n).flat(), a = g(0), b = g(3), x0 = a[0][0], y0 = a[0][1], x1 = b[0][0], y1 = b[0][1];
    let d = 0; a.forEach((q, i) => { d = Math.max(d, Math.hypot(q[0] - x0 - (b[i][0] - x1), q[1] - y0 - (b[i][1] - y1))) }); return d }; return [shape(0), shape(.6)] });
  check('textMessy: with Messiness up, the same letter comes out different each time (and identical at 0)', mess[0] < .01 && mess[1] > .3, mess.map(v => v.toFixed(2)).join(' / ') + ' mm');
  const long = await page.evaluate(() => { const s = __t.hwSet(); s.mess = .5; s.size = 6; const txt = Array(400).fill('ena dve tri štiri').join(' '); const t0 = performance.now(), P = __t.hwPages(txt, 0);
    const A = __t.sheet(), inside = P.every(pg => pg.every(pl => pl.every(q => q[0] >= 5 && q[0] <= A[0] - 5 && q[1] >= 5 && q[1] <= A[1] - 5))); return { pages: P.length, inside, ms: performance.now() - t0 } });
  check('textPages: long text flows onto more pages and stays inside the margins', long.pages >= 2 && long.inside, JSON.stringify(long));
  check('textSpeed: laying out several pages takes under 2 s', long.ms < 2000, Math.round(long.ms) + ' ms');
  // slicing: the text in the box is what gets drawn; the page picker chooses which page
  await page.evaluate(() => { const ta = document.querySelector('#txtIn'); ta.value = Array(300).fill('Šola čaka žabe').join(' '); ta.dispatchEvent(new Event('input')) });
  await page.evaluate(() => __t.go('style')); await page.waitForTimeout(300);
  const pg = await page.evaluate(() => document.querySelector('#txtPage') && document.querySelector('#txtPage').textContent);
  check('textPagePicker: the Style step shows which page is drawn', /1 \/ [2-9]/.test(pg || ''), JSON.stringify(pg));
  await page.click('#doSlice'); await page.waitForTimeout(2500);
  const g1 = await page.evaluate(() => __t.G().length); await page.evaluate(() => __t.go('style')); await page.click('#txtNext'); await page.click('#doSlice'); await page.waitForTimeout(2500);
  const g2 = await page.evaluate(() => [__t.G().length, document.querySelector('#txtPage').textContent]);
  check('textSlice: page 1 and page 2 slice into G-code', g1 > 200 && g2[0] > 200 && /^2 \//.test(g2[1]), JSON.stringify([g1, g2]));
  await page.evaluate(() => __t.go('image')); await page.setInputFiles('#fileIn', F.txt); await page.waitForTimeout(400);
  check('textTxt: a .txt file is read too', (await page.evaluate(() => document.querySelector('#txtIn').value)) === 'Kratek zapis\nže dve vrstici', '');
  await page.setInputFiles('#fileIn', F.bad); await page.waitForTimeout(400);
  check('textBad: a broken Word file gives a clear message and keeps the text', (await page.evaluate(() => document.querySelector('#toast').textContent)) === "Couldn't read that Word file" && (await page.evaluate(() => document.querySelector('#txtIn').value)) === 'Kratek zapis\nže dve vrstici', await page.evaluate(() => document.querySelector('#toast').textContent));
  check('no page errors', errors.length === 0, errors.join('; '));
  await browser.close(); finish();
})();
