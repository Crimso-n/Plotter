// A stand-in for ESP3D 3.0's HTTP API that answers the way the real handlers do:
//  - GET  /command?cmd=[ESP701]  -> 200 text: "no stream" | "processing" | "pause"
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
        return res.end(cmd.startsWith('[ESP701]') ? o.stream : cmd.startsWith('[ESP700]') ? o.start : 'ok');
      }
      res.writeHead(404); res.end();
    });
  });
  return new Promise(r => srv.listen(0, '127.0.0.1', () => r({ port: srv.address().port, reqs, close: () => new Promise(c => srv.close(c)) })));
}
module.exports = { startMock };
