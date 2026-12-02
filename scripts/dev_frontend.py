"""Development-only frontend server, proxying GET /api and /docs to FastAPI."""
import os
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.request import urlopen, Request
from urllib.error import HTTPError, URLError

ROOT = Path(__file__).resolve().parents[1] / 'frontend'
BACKEND = os.getenv('BACKEND_URL','http://127.0.0.1:8000').rstrip('/')
class Handler(SimpleHTTPRequestHandler):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,directory=str(ROOT),**kwargs)
    def do_GET(self):
        if self.path.startswith('/api/') or self.path in ('/docs','/openapi.json','/redoc'):
            try:
                try:
                    response = urlopen(Request(BACKEND+self.path,headers={'Accept':'application/json'}),timeout=15)
                except HTTPError as exc:
                    response = exc
                with response:
                    body=response.read(); self.send_response(response.status); self.send_header('Content-Type',response.headers.get('Content-Type','application/json')); self.send_header('Content-Length',str(len(body))); self.end_headers(); self.wfile.write(body)
            except (URLError, TimeoutError, OSError):
                body=b'{"detail":"Backend unavailable"}'; self.send_response(502); self.send_header('Content-Type','application/json'); self.send_header('Content-Length',str(len(body))); self.end_headers(); self.wfile.write(body)
        else:
            super().do_GET()
if __name__=='__main__':
    port=int(os.getenv('FRONTEND_PORT','5173'))
    print(f'Frontend: http://127.0.0.1:{port} (API proxy: {BACKEND})',flush=True)
    ThreadingHTTPServer(('127.0.0.1',port),Handler).serve_forever()
