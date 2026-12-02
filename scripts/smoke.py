"""Start a local production-mode HTTP server and check actual HTTP responses."""
import json
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
with socket.socket() as sock:
    sock.bind(('127.0.0.1', 0))
    port = sock.getsockname()[1]
base = f'http://127.0.0.1:{port}'
p = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'backend.app.main:app', '--host', '127.0.0.1', '--port', str(port)], cwd=ROOT)
try:
    for _ in range(60):
        if p.poll() is not None:
            raise RuntimeError('Server exited')
        try:
            with urlopen(base + '/api/v1/health', timeout=1) as response:
                assert json.load(response)['status'] == 'ok'
            break
        except OSError:
            time.sleep(.1)
    else:
        raise RuntimeError('Server not ready')
    def get(path):
        with urlopen(base + path, timeout=15) as response:
            assert response.status == 200
            return response.read()
    assert '股市脉搏' in get('/').decode()
    assert b'fetch' in get('/src/api.js')
    q = json.loads(get('/api/v1/stocks/NVDA/quote'))
    h = json.loads(get('/api/v1/stocks/NVDA/history?range=1Y'))
    assert q['symbol'] == h['symbol'] == 'NVDA'
    assert h['points'][-1]['close'] == q['price'] and len(h['points']) == 252
    print('HTTP smoke PASS: home, static JS, health, quote, history.')
finally:
    p.terminate()
    try:
        p.wait(timeout=5)
    except subprocess.TimeoutExpired:
        p.kill(); p.wait()
