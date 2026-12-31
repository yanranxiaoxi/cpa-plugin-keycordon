"""Run with python3 smoke.py /path/to/cli-proxy-api or --gate /path/to/keycordon /path/to/config.yaml."""
import http.server
import json
import os
import pathlib
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

secret = 'ghp_' + secrets.token_hex(18)
seen = []


class Echo(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        raw = self.rfile.read(int(self.headers['Content-Length']))
        req = json.loads(raw)
        text = req['messages'][-1]['content']
        seen.append(secret.encode() not in raw and 'SECRET_' in text)
        stream = req.get('stream')
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream' if stream else 'application/json')
        self.end_headers()

        def message(s):
            return json.dumps({'id': 'chatcmpl-test', 'object': 'chat.completion.chunk' if stream else 'chat.completion',
                               'model': 'test', 'choices': [{'index': 0, 'delta' if stream else 'message':
                               {'role': 'assistant', 'content': s}, 'finish_reason': None}]})
        if stream:
            for part in ([text[:12], text[12:]] if len(seen) == 3 else [text]):
                self.wfile.write(('data: ' + message(part) + '\n\n').encode())
            self.wfile.write(b'data: [DONE]\n\n')
        else:
            self.wfile.write(message(text).encode())


server = http.server.HTTPServer(('127.0.0.1', 0), Echo)
threading.Thread(target=server.serve_forever, daemon=True).start()
gate = sys.argv[1] == '--gate'
with tempfile.TemporaryDirectory(dir='.') as tmp:
    root = pathlib.Path(tmp).resolve()
    upstream = f'http://127.0.0.1:{server.server_port}'
    env = os.environ.copy()
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    if gate:
        env['KEYCORDON_MASTER_KEY'] = secrets.token_hex(32)
        args = [str(pathlib.Path(sys.argv[2]).resolve()), 'serve', '-config', str(pathlib.Path(sys.argv[3]).resolve()),
                '-upstream', upstream, '-listen', f'0.0.0.0:{port}']
    else:
        conf = root / 'config.yaml'
        conf.write_text(f'''host: 127.0.0.1
port: {port}
auth-dir: {root}/auth
api-keys: [local-test]
remote-management:
  disable-control-panel: true
plugins:
  enabled: true
  dir: {pathlib.Path('plugins').resolve()}
  configs:
    keycordon:
      enabled: true
      priority: 100
openai-compatibility:
  - name: mock
    base-url: {upstream}/v1
    api-key-entries:
      - api-key: dummy
    models:
      - name: test
''')
        args = [str(pathlib.Path(sys.argv[1]).resolve()), '-local-model', '-config', str(conf)]
    p = subprocess.Popen(args, cwd=root, env=env)
    try:
        client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        base = f'http://127.0.0.1:{port}'
        url = base + '/v1/chat/completions'
        for _ in range(150):
            if p.poll() is not None:
                raise RuntimeError('Host exited during startup')
            try:
                socket.create_connection(('127.0.0.1', port), .1).close()
                break
            except OSError:
                time.sleep(.05)
        if gate:
            assert client.open(base + '/_keycordon/healthz', timeout=5).status == 200
            try:
                client.open(url, b'{}', timeout=5)
                raise AssertionError('missing caller accepted')
            except urllib.error.HTTPError as exc:
                assert exc.code == 401 and not seen
        for index, stream in enumerate([False, True, True], 1):
            data = json.dumps({'stream': stream, 'model': 'test', 'messages': [{'role': 'user', 'content': 'token ' + secret}]}).encode()
            request = urllib.request.Request(url, data, {'Authorization': 'Bearer local-test', 'Content-Type': 'application/json'})
            out = client.open(request, timeout=10).read()
            assert len(seen) == index and seen[-1] and secret.encode() in out
            print('case', index, 'masked and restored')
    finally:
        p.terminate()
        p.wait(timeout=5)
        server.shutdown()
