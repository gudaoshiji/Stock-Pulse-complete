import os
import re
from datetime import datetime, timezone
from pathlib import Path
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from .data import CATALOG, MockDataAdapter, normalize
from .intel.api import router as intel_router
from .market.api import router as market_router
from .schemas import History, Quote, Range, SearchResult

app = FastAPI(title='Stock Pulse API', version='1.2.0', description='A-share daily bars and legacy mock API plus local real public-disclosure ingestion.')
origins = os.getenv('CORS_ORIGINS','http://localhost:5173,http://127.0.0.1:5173').split(',')
app.add_middleware(CORSMiddleware,allow_origins=[x.strip() for x in origins if x.strip()],allow_methods=['GET','POST'],allow_headers=['Accept','Content-Type'])
adapter = MockDataAdapter()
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
    return {'status':'ok','data_source':'mock','daily_source':'tencent','daily_adjustment':'none','timestamp':datetime.now(timezone.utc).isoformat()}

@app.get('/api/v1/stocks/search',response_model=SearchResult)
def search(q: str = Query('',max_length=64)):
    return SearchResult(items=adapter.search(q))

@app.get('/api/v1/stocks/{symbol}/quote',response_model=Quote)
def quote(symbol: str):
    return adapter.quote(valid_symbol(symbol))

@app.get('/api/v1/stocks/{symbol}/history',response_model=History)
def history(symbol: str, range: Range = '1D'):
    return adapter.history(valid_symbol(symbol),range)

# Mount after API routes; separate frontend source is served as native ES modules.
frontend = Path(__file__).resolve().parents[2] / 'frontend'
app.mount('/',StaticFiles(directory=frontend,html=True),name='frontend')

