// A stand-in for ESP3D's HTTP API: POST /files (multipart upload) and GET /command?cmd=...
const http = require('http');
function startMock(mode = 'ok') {
  const reqs = [];
  const srv = http.createServer((req, res) => {
    let body = [];
    req.on('data', c => body.push(c));
    req.on('end', () => {
      body = Buffer.concat(body).toString('latin1');
      reqs.push({ method: req.method, url: req.url, body });
      res.setHeader('Access-Control-Allow-Origin', '*');
      if (req.method === 'OPTIONS') { res.writeHead(204); return res.end() }
      if (req.url.startsWith('/files')) {
        if (mode === 'full') { res.writeHead(500, { 'Content-Type': 'application/json' }); return res.end('{"status":"Upload rejected"}') }
        res.writeHead(200, { 'Content-Type': 'application/json' }); return res.end('{"files":[],"path":"/","status":"ok"}');
      }
      if (req.url.startsWith('/command')) { res.writeHead(200, { 'Content-Type': 'text/plain' }); return res.end('ok') }
      res.writeHead(404); res.end();
    });
  });
  return new Promise(r => srv.listen(0, '127.0.0.1', () => r({ port: srv.address().port, reqs, close: () => new Promise(c => srv.close(c)) })));
}
module.exports = { startMock };
