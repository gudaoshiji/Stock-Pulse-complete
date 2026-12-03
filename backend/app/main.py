import os
import re
from threading import Lock
from datetime import datetime, timezone
from pathlib import Path
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from .data import CATALOG, MockDataAdapter, normalize
from .real_data import AlphaVantageAdapter
from .schemas import History, Quote, Range, SearchResult

app = FastAPI(title='Stock Pulse API', version='2.0.0', description='Educational mock and Alpha Vantage market data API.')
origins = os.getenv('CORS_ORIGINS','http://localhost:5173,http://127.0.0.1:5173').split(',')
app.add_middleware(CORSMiddleware,allow_origins=[x.strip() for x in origins if x.strip()],allow_methods=['GET'],allow_headers=['Accept'])
mock_adapter = MockDataAdapter()
real_adapter = None
real_adapter_lock = Lock()

def selected_adapter(mode: str):
    global real_adapter
    if mode == 'mock':
        return mock_adapter
    if mode != 'real':
        raise HTTPException(422, 'mode 仅支持 mock 或 real')
    if real_adapter is None:
        with real_adapter_lock:
            if real_adapter is None:
                try:
                    real_adapter = AlphaVantageAdapter()
                except ValueError as exc:
                    raise HTTPException(503, str(exc)) from None
    return real_adapter

def default_mode() -> str:
    mode = os.getenv('MARKET_DATA_MODE', 'mock').strip().lower()
    if mode not in ('mock', 'real'):
        raise RuntimeError('MARKET_DATA_MODE must be mock or real')
    return mode

def valid_symbol(symbol: str) -> str:
    normalized = normalize(symbol)
    if not re.fullmatch(r'[A-Z0-9][A-Z0-9.\-]{0,15}', normalized):
        raise HTTPException(400,'股票代码格式不正确')
    if normalized not in CATALOG:
        raise HTTPException(404,'暂不支持该股票代码，请选择示例标的')
    return normalized

@app.get('/api/v1/health')
def health():
    return {'status':'ok','data_source':default_mode(),'timestamp':datetime.now(timezone.utc).isoformat()}

@app.get('/api/v1/market-data/stats')
def market_data_stats():
    return selected_adapter('real').usage_stats()

@app.get('/api/v1/stocks/search',response_model=SearchResult)
def search(q: str = Query('',max_length=64), mode: str = Query(default_mode()), expand: bool = True):
    adapter = selected_adapter(mode)
    items = adapter.search(q, expand=expand) if mode == 'real' else adapter.search(q)
    if mode == 'real':
        items = [item for item in items if adapter.supports(item.symbol)]
    return SearchResult(items=items)

@app.get('/api/v1/stocks/{symbol}/quote',response_model=Quote)
def quote(symbol: str, mode: str = Query(default_mode())):
    symbol = normalize(symbol)
    if mode == 'mock':
        symbol = valid_symbol(symbol)
    return selected_adapter(mode).quote(symbol)

@app.get('/api/v1/stocks/{symbol}/history',response_model=History)
def history(symbol: str, range: Range = '1D', mode: str = Query(default_mode())):
    symbol = normalize(symbol)
    if mode == 'mock':
        symbol = valid_symbol(symbol)
    return selected_adapter(mode).history(symbol,range)

# Mount after API routes; separate frontend source is served as native ES modules.
frontend = Path(__file__).resolve().parents[2] / 'frontend'
app.mount('/',StaticFiles(directory=frontend,html=True),name='frontend')
