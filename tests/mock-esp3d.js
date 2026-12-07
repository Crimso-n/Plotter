// A stand-in for ESP3D 3.0's HTTP API that answers the way the real handlers do:
//  - GET  /command?cmd=[ESP701]  -> 200 text: "no stream" | "processing" | "pause"
//  - GET  /command?cmd=[ESP701]json -> 200 {"cmd":"701","status":"ok","data":{"status":"processing","total":"N","processed":"P",...}}
//                                    | data:"pause" | data:"no stream" | status "error" with data {"status":"no stream","code":"N"}
//  - GET  /command?cmd=[ESP701]action=PAUSE|RESUME|ABORT -> "ok" and the stream state changes
//  - GET  /command?cmd=[ESP700]/file -> 200 text: "ok", or an error text such as "Streaming already in progress"
//  - GET  /files?path=/          -> 200 JSON listing with formatted "total"/"used" and each file's "size"
//  - POST /files (multipart)      -> 200 {"status":"ok"} | 200 {"status":"Upload failed"} |
//                                    500 "Upload rejected" WITHOUT a CORS header (pushError skips set_http_headers)
const http = require('http');
function startMock(opts = {}) {
  const o = Object.assign({ stream: 'no stream', start: 'ok', upload: 'ok', total: '3.88 MB', used: '12.00 KB', files: [] }, opts);
  const reqs = [];
  const srv = http.createServer((req, res) => {
    let body = [];
    req.on('data', c => body.push(c));
    req.on('end', () => {
      body = Buffer.concat(body).toString('latin1');
      reqs.push({ method: req.method, url: req.url, body });
      const cors = () => res.setHeader('Access-Control-Allow-Origin', '*');
      if (req.method === 'OPTIONS') { cors(); res.writeHead(200); return res.end() }
      if (req.url.startsWith('/files') && req.method === 'POST') {
        if (o.upload === 'reject') { res.writeHead(500, { 'Content-Type': 'text/xml' }); return res.end('Upload rejected') }
        const sz = /name="\/drawing\.gcodeS"\r\n\r\n(\d+)/.exec(body); if (sz) o.lastSize = +sz[1];
        cors(); res.writeHead(200, { 'Content-Type': 'text/plain' });
        return res.end(JSON.stringify({ status: o.upload === 'failed' ? 'Upload failed' : 'ok' }));
      }
      if (req.url.startsWith('/files')) {
        cors(); res.writeHead(200, { 'Content-Type': 'application/json' });
        return res.end(JSON.stringify({ files: o.files, path: '/', occupation: '0', status: 'ok', total: o.total, used: o.used }));
      }
      if (req.url.startsWith('/command')) {
        cors(); res.writeHead(200, { 'Content-Type': 'text/plain' });
        const cmd = decodeURIComponent(req.url.split('cmd=')[1] || '');
        if (cmd.startsWith('[ESP701]') && /action=/.test(cmd)) {
          const a = cmd.split('action=')[1].trim().toUpperCase();
          o.stream = a === 'PAUSE' ? 'pause' : a === 'RESUME' ? 'processing' : 'no stream';
          return res.end('ok');
        }
        if (cmd.startsWith('[ESP701]') && /json/.test(cmd)) {
          let r;
          if (o.code) r = { cmd: '701', status: 'error', data: { status: 'no stream', code: String(o.code) } };
          else if (o.stream === 'processing') r = { cmd: '701', status: 'ok', data: { status: 'processing', total: String(o.total701 || 0), processed: String(o.processed || 0), type: '1', name: '/drawing.gcode' } };
          else r = { cmd: '701', status: 'ok', data: o.stream };
          return res.end(JSON.stringify(r));
        }
        if (cmd.startsWith('[ESP700]') && o.start === 'ok') { o.stream = 'processing'; o.processed = 0; o.total701 = o.lastSize || 0 }
        return res.end(cmd.startsWith('[ESP701]') ? o.stream : cmd.startsWith('[ESP700]') ? o.start : 'ok');
      }
      res.writeHead(404); res.end();
    });
  });
  return new Promise(r => srv.listen(0, '127.0.0.1', () => r({ port: srv.address().port, reqs, o, close: () => new Promise(c => srv.close(c)) })));
}
module.exports = { startMock };
