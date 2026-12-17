import os
import re
from datetime import datetime, timezone
from pathlib import Path
from fastapi.responses import FileResponse, RedirectResponse
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from .data import CATALOG, MockDataAdapter, normalize
from .intel.api import router as intel_router
from .market.api import router as market_router
from .schemas import History, Quote, Range, SearchResult

MARKET_MODE = os.getenv('MARKET_MODE', 'real').strip().lower()
if MARKET_MODE not in {'real', 'demo', 'test'}:
    raise RuntimeError('MARKET_MODE must be real, demo or test')
MOCK_ENABLED = MARKET_MODE in {'demo', 'test'}

app = FastAPI(title='Stock Pulse API', version='1.3.0', description='Real A-share daily bars with local public-disclosure ingestion.')
origins = os.getenv('CORS_ORIGINS','http://localhost:5173,http://127.0.0.1:5173').split(',')
app.add_middleware(CORSMiddleware,allow_origins=[x.strip() for x in origins if x.strip()],allow_methods=['GET','POST'],allow_headers=['Accept','Content-Type'])

@app.middleware('http')
async def revalidate_frontend_assets(request, call_next):
    response = await call_next(request)
    path = request.url.path
    if path == '/' or path.endswith(('.html', '.js', '.css')):
        # Keep browser copies and ETags, but require a lightweight validation
        # after deployments so HTML and its imported ES modules stay in sync.
        response.headers['Cache-Control'] = 'no-cache, must-revalidate'
    return response

adapter = MockDataAdapter() if MOCK_ENABLED else None
app.include_router(intel_router)
app.include_router(market_router)

def valid_symbol(symbol: str) -> str:
    normalized = normalize(symbol)
    if not re.fullmatch(r'[A-Z0-9][A-Z0-9.\-]{0,15}', normalized):
        raise HTTPException(400,'股票代码格式不正确')
    if normalized not in CATALOG:
        raise HTTPException(404,'暂不支持该股票代码，请选择示例标的')
    return normalized

@app.get('/api/v1/health')
def health():
    return {'status':'ok','market_mode':MARKET_MODE,'data_source':'mock' if MOCK_ENABLED else 'real',
            'daily_source':'tencent','daily_adjustment':'none','timestamp':datetime.now(timezone.utc).isoformat()}

@app.get('/')
def home():
    if MOCK_ENABLED:
        return RedirectResponse('/demo?demo=1', status_code=307)
    return FileResponse(Path(__file__).resolve().parents[2] / 'frontend' / 'index.html')

@app.get('/api/v1/config')
def public_config():
    return {'market_mode': MARKET_MODE}

@app.get('/demo')
def demo_page():
    if not MOCK_ENABLED:
        raise HTTPException(404, 'Not found')
    return FileResponse(Path(__file__).resolve().parents[1] / 'dev' / 'demo.html')

@app.get('/api/v1/stocks/search',response_model=SearchResult)
def search(q: str = Query('',max_length=64)):
    if not MOCK_ENABLED:
        raise HTTPException(404, 'Mock market API is disabled')
    return SearchResult(items=adapter.search(q))

@app.get('/api/v1/stocks/{symbol}/quote',response_model=Quote)
def quote(symbol: str):
    if not MOCK_ENABLED:
        raise HTTPException(404, 'Mock market API is disabled')
    return adapter.quote(valid_symbol(symbol))

@app.get('/api/v1/stocks/{symbol}/history',response_model=History)
def history(symbol: str, range: Range = '1D'):
    if not MOCK_ENABLED:
        raise HTTPException(404, 'Mock market API is disabled')
    return adapter.history(valid_symbol(symbol),range)

# Mount after API routes; separate frontend source is served as native ES modules.
frontend = Path(__file__).resolve().parents[2] / 'frontend'
app.mount('/',StaticFiles(directory=frontend,html=True),name='frontend')
