"""Alpha Vantage daily market data adapter using only the Python standard library."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
import json
import os
from pathlib import Path
import re
import sqlite3
from threading import Lock
from time import monotonic, sleep, time
from typing import Callable
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import ProxyHandler, Request, build_opener

from fastapi import HTTPException

from .data import CATALOG, MockDataAdapter, normalize, stock
from .schemas import Candle, History, Quote, Range, Stock

API_URL = 'https://www.alphavantage.co/query'
DEFAULT_SYMBOLS = {'AAPL', 'NVDA', 'TSLA', 'MSFT'}
SYMBOL_PATTERN = re.compile(r'[A-Z0-9][A-Z0-9.\-]{0,15}')
REGION_MARKETS = {
    'united states': 'US', 'hong kong': 'HK', 'china': 'CN',
    'united kingdom': 'UK', 'canada': 'CA', 'japan': 'JP',
    'india': 'IN', 'germany': 'DE',
}


class MarketDataError(Exception):
    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code


@dataclass
class CacheEntry:
    value: object
    saved_at: float
    expires_at: float


class AlphaVantageAdapter:
    """Provides end-of-day quotes and daily/weekly bars for configured symbols."""

    def __init__(self):
        self.api_key = os.getenv('ALPHA_VANTAGE_API_KEY', '').strip()
        self.is_demo = self.api_key.casefold() == 'demo'
        self.proxy = os.getenv('MARKET_DATA_PROXY', '').strip()
        self.timeout = self._number('MARKET_DATA_TIMEOUT_SECONDS', 5, minimum=1, maximum=20)
        self.cache_ttl = self._number('MARKET_DATA_CACHE_TTL_SECONDS', 21600, minimum=30, maximum=86400)
        self.stale_ttl = self._number('MARKET_DATA_STALE_TTL_SECONDS', 86400, minimum=0, maximum=604800)
        try:
            configured = json.loads(os.getenv('ALPHA_VANTAGE_SYMBOL_MAP', '{}'))
            if not isinstance(configured, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in configured.items()):
                raise ValueError
        except (TypeError, ValueError):
            raise ValueError('ALPHA_VANTAGE_SYMBOL_MAP must be a JSON object of project symbols to provider symbols')
        self.symbol_map = {normalize(key): value.strip() for key, value in configured.items()}
        self.opener = build_opener(self._proxy_handler())
        self.catalog = MockDataAdapter()
        self.dynamic_catalog: dict[str, Stock] = {}
        self.dynamic_symbols: dict[str, str] = {}
        self.cache: dict[tuple[str, str], CacheEntry] = {}
        self.cache_locks: dict[tuple[str, str], Lock] = {}
        self.cache_guard = Lock()
        self.stats_guard = Lock()
        self.stats = {'external_requests': 0, 'cache_hits': 0, 'cache_misses': 0, 'stale_cache_hits': 0, 'persistent_cache_hits': 0, 'requests_by_function': {}}
        persist_setting = os.getenv('MARKET_DATA_PERSIST_CACHE', 'false').strip().casefold()
        if persist_setting not in ('true', 'false', '1', '0', 'yes', 'no'):
            raise ValueError('MARKET_DATA_PERSIST_CACHE must be true or false')
        self.persistent_cache_enabled = persist_setting in ('true', '1', 'yes')
        configured_path = os.getenv('MARKET_DATA_CACHE_PATH', '').strip()
        self.cache_path = Path(configured_path).expanduser() if configured_path else Path(__file__).resolve().parents[2] / '.cache' / 'alpha-vantage.sqlite3'
        self.storage_guard = Lock()
        if self.persistent_cache_enabled:
            self._initialize_persistent_cache()

    @staticmethod
    def _number(name: str, default: int, minimum: int, maximum: int) -> int:
        try:
            value = int(os.getenv(name, str(default)))
        except ValueError:
            raise ValueError(f'{name} must be an integer')
        if not minimum <= value <= maximum:
            raise ValueError(f'{name} must be between {minimum} and {maximum}')
        return value

    def _proxy_handler(self):
        if not self.proxy:
            return ProxyHandler()
        if not self.proxy.startswith(('http://', 'https://')):
            raise ValueError('MARKET_DATA_PROXY must start with http:// or https://')
        return ProxyHandler({'http': self.proxy, 'https': self.proxy})

    def _initialize_persistent_cache(self):
        try:
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            if os.name != 'nt':
                os.chmod(self.cache_path.parent, 0o700)
            with sqlite3.connect(self.cache_path, timeout=3) as database:
                database.execute('CREATE TABLE IF NOT EXISTS market_cache (cache_key TEXT PRIMARY KEY, saved_at REAL NOT NULL, payload TEXT NOT NULL)')
                database.execute('DELETE FROM market_cache WHERE saved_at < ?', (time() - self.cache_ttl - self.stale_ttl,))
            if os.name != 'nt':
                os.chmod(self.cache_path, 0o600)
        except (OSError, sqlite3.Error) as exc:
            raise ValueError(f'Unable to initialize persistent market cache: {exc.__class__.__name__}') from None

    def _cache_key_text(self, key: tuple[str, str]) -> str:
        return json.dumps(key, ensure_ascii=True, separators=(',', ':'))

    def _load_persistent_cache(self, key: tuple[str, str], now: float) -> CacheEntry | None:
        if not self.persistent_cache_enabled or key[0] not in ('daily', 'weekly'):
            return None
        try:
            with self.storage_guard, sqlite3.connect(self.cache_path, timeout=3) as database:
                row = database.execute('SELECT saved_at, payload FROM market_cache WHERE cache_key = ?', (self._cache_key_text(key),)).fetchone()
                if row is None:
                    return None
                saved_wall, payload = row
                age = max(0, time() - saved_wall)
                if age > self.cache_ttl + self.stale_ttl:
                    database.execute('DELETE FROM market_cache WHERE cache_key = ?', (self._cache_key_text(key),))
                    return None
                value = [Candle.model_validate(item) for item in json.loads(payload)]
                saved_at = now - age
                return CacheEntry(value, saved_at, saved_at + self.cache_ttl)
        except (OSError, sqlite3.Error, TypeError, ValueError, json.JSONDecodeError):
            return None

    def _store_persistent_cache(self, key: tuple[str, str], value: object):
        if not self.persistent_cache_enabled or key[0] not in ('daily', 'weekly'):
            return
        payload = json.dumps([item.model_dump(mode='json') for item in value], separators=(',', ':'))
        try:
            with self.storage_guard, sqlite3.connect(self.cache_path, timeout=3) as database:
                database.execute('INSERT INTO market_cache(cache_key, saved_at, payload) VALUES(?, ?, ?) ON CONFLICT(cache_key) DO UPDATE SET saved_at=excluded.saved_at, payload=excluded.payload', (self._cache_key_text(key), time(), payload))
                database.execute('DELETE FROM market_cache WHERE saved_at < ?', (time() - self.cache_ttl - self.stale_ttl,))
        except (OSError, sqlite3.Error):
            # A disk cache failure must not make an otherwise valid upstream quote fail.
            return

    def _record_external_request(self, function: str):
        with self.stats_guard:
            self.stats['external_requests'] += 1
            counts = self.stats['requests_by_function']
            counts[function] = counts.get(function, 0) + 1

    def _record_cache(self, counter: str):
        with self.stats_guard:
            self.stats[counter] += 1

    def usage_stats(self) -> dict:
        with self.stats_guard:
            counts = {key: value for key, value in self.stats.items()}
            counts['requests_by_function'] = dict(self.stats['requests_by_function'])
        return {
            'provider': 'alpha_vantage',
            'scope': 'since_process_start',
            'persistent_cache_enabled': self.persistent_cache_enabled,
            **counts,
        }

    def search(self, query: str, expand: bool = True) -> list[Stock]:
        normalized_query = query.strip()
        local = [item for item in self.catalog.search(normalized_query) if self.supports(item.symbol)]
        if not normalized_query or len(normalized_query) < 2 or not expand:
            return self._merge_search_results(local, [])

        exact_local = [item for item in local if item.symbol.casefold() == normalized_query.casefold() or item.name.casefold() == normalized_query.casefold()]
        if exact_local:
            return self._merge_search_results(local, [])

        query_key = normalized_query.casefold()
        dynamic, _ = self._cached(
            ('search', query_key),
            lambda: self._parse_search(self._request_json('SYMBOL_SEARCH', None, {'keywords': normalized_query})),
            persist=False,
        )
        return self._merge_search_results(local, dynamic)

    @staticmethod
    def _merge_search_results(local: list[Stock], dynamic: list[Stock]) -> list[Stock]:
        results = []
        seen = set()
        for item in local + dynamic:
            key = item.symbol.casefold()
            if key not in seen:
                results.append(item)
                seen.add(key)
        return results

    def _parse_search(self, payload: dict) -> list[Stock]:
        matches = payload.get('bestMatches', [])
        if not isinstance(matches, list):
            raise HTTPException(502, '行情搜索响应格式无效')
        results = []
        for match in matches:
            if not isinstance(match, dict):
                continue
            provider_symbol = str(match.get('1. symbol', '')).strip()
            if not SYMBOL_PATTERN.fullmatch(provider_symbol.upper()):
                continue
            symbol = normalize(provider_symbol)
            if symbol in CATALOG:
                item = stock(symbol)
                self.dynamic_symbols[symbol] = provider_symbol
            else:
                name = str(match.get('2. name', '')).strip()
                region = str(match.get('4. region', 'Unknown')).strip()
                currency = str(match.get('8. currency', '—')).strip() or '—'
                kind = str(match.get('3. type', '')).strip().casefold()
                item = Stock(
                    symbol=symbol,
                    name=name or symbol,
                    market=REGION_MARKETS.get(region.casefold(), region.upper()[:8]),
                    exchange=region or 'Unknown market',
                    currency=currency,
                    is_index='index' in kind,
                )
                self.dynamic_symbols[symbol] = provider_symbol
                self.dynamic_catalog[symbol] = item
            results.append(item)
        return results

    def supports(self, symbol: str) -> bool:
        symbol = normalize(symbol)
        return symbol in self.symbol_map or symbol in DEFAULT_SYMBOLS or symbol in self.dynamic_symbols

    def _provider_symbol(self, symbol: str) -> str:
        symbol = normalize(symbol)
        if symbol in self.symbol_map:
            return self.symbol_map[symbol]
        if symbol in DEFAULT_SYMBOLS:
            return symbol
        if symbol in self.dynamic_symbols:
            return self.dynamic_symbols[symbol]
        if symbol in CATALOG:
            raise HTTPException(422, f'{symbol} 尚未配置并验证 Alpha Vantage 代码映射')
        raise HTTPException(404, '该代码未出现在 Alpha Vantage 可用搜索结果中')

    def _stock_metadata(self, symbol: str) -> Stock:
        if symbol in CATALOG:
            return stock(symbol)
        metadata = self.dynamic_catalog.get(symbol)
        if metadata is None:
            raise HTTPException(404, '请先使用真实行情搜索找到该标的')
        return metadata

    def _request_json(self, function: str, symbol: str | None, parameters: dict | None = None) -> dict:
        if not self.api_key:
            raise HTTPException(503, '真实行情尚未配置 API Key。请设置 ALPHA_VANTAGE_API_KEY')
        query_values = {'function': function, 'apikey': self.api_key}
        if symbol:
            query_values['symbol'] = symbol
        if parameters:
            query_values.update(parameters)
        query = urlencode(query_values)
        request = Request(f'{API_URL}?{query}', headers={'Accept': 'application/json', 'User-Agent': 'Stock-Pulse/2.0'})
        last_error = None
        for attempt in range(2):
            try:
                self._record_external_request(function)
                with self.opener.open(request, timeout=self.timeout) as response:
                    if response.status >= 500:
                        raise MarketDataError('行情服务暂时不可用', 502)
                    payload = json.loads(response.read(2_000_001))
                if not isinstance(payload, dict):
                    raise MarketDataError('行情服务返回了无法识别的数据')
                message = payload.get('Note') or payload.get('Information')
                if message:
                    lower = message.casefold()
                    if 'call frequency' in lower or 'rate limit' in lower or 'requests per day' in lower:
                        raise MarketDataError('行情服务已达到免费调用频率限制，请稍后重试', 429)
                    raise MarketDataError('行情服务暂时拒绝了请求，请检查 API Key 和套餐权限', 502)
                if 'Error Message' in payload:
                    raise HTTPException(404, '该代码未被当前行情源识别')
                return payload
            except HTTPException:
                raise
            except HTTPError as exc:
                if exc.code == 429:
                    raise HTTPException(429, '行情服务已达到调用频率限制，请稍后重试') from None
                if exc.code in (401, 403):
                    raise HTTPException(503, '行情服务拒绝访问，请检查 API Key 和免费套餐权限') from None
                if attempt == 0 and exc.code >= 500:
                    last_error = exc
                    sleep(0.25)
                    continue
                raise MarketDataError('行情服务暂时不可用', 502)
            except (URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
                last_error = exc
                if attempt == 0:
                    sleep(0.25)
                    continue
                raise HTTPException(502, '无法连接行情服务，请检查网络代理或稍后重试') from None
            except MarketDataError as exc:
                if attempt == 0 and exc.status_code == 502:
                    last_error = exc
                    sleep(0.25)
                    continue
                raise HTTPException(exc.status_code, str(exc)) from None
        raise HTTPException(502, '行情服务暂时不可用') from last_error

    def _cached(self, key: tuple[str, str], fetch: Callable[[], object], persist: bool = True) -> tuple[object, bool]:
        with self.cache_guard:
            lock = self.cache_locks.setdefault(key, Lock())
        with lock:
            now = monotonic()
            entry = self.cache.get(key)
            from_persistent_cache = False
            if entry is None and persist:
                entry = self._load_persistent_cache(key, now)
                if entry is not None:
                    self.cache[key] = entry
                    from_persistent_cache = True
            if entry and now < entry.expires_at:
                self._record_cache('cache_hits')
                if from_persistent_cache:
                    self._record_cache('persistent_cache_hits')
                return entry.value, False
            self._record_cache('cache_misses')
            try:
                value = fetch()
            except HTTPException:
                if entry and now - entry.saved_at <= self.cache_ttl + self.stale_ttl:
                    self._record_cache('stale_cache_hits')
                    if from_persistent_cache:
                        self._record_cache('persistent_cache_hits')
                    return entry.value, True
                raise
            except MarketDataError as exc:
                if entry and now - entry.saved_at <= self.cache_ttl + self.stale_ttl:
                    self._record_cache('stale_cache_hits')
                    if from_persistent_cache:
                        self._record_cache('persistent_cache_hits')
                    return entry.value, True
                raise HTTPException(exc.status_code, str(exc)) from None
            self.cache[key] = CacheEntry(value, now, now + self.cache_ttl)
            if persist:
                self._store_persistent_cache(key, value)
            return value, False

    @staticmethod
    def _number_field(payload: dict, key: str, integer: bool = False):
        try:
            value = float(payload[key])
            if value < 0 or value != value or value in (float('inf'), float('-inf')):
                raise ValueError
            return int(value) if integer else value
        except (KeyError, TypeError, ValueError):
            raise HTTPException(502, f'行情源字段“{key}”缺失或不是有效数值') from None

    def _quote_data(self, symbol: str) -> tuple[dict, bool]:
        provider_symbol = self._provider_symbol(symbol)
        bars, stale = self._series(symbol)
        if len(bars) < 2:
            raise HTTPException(502, '免费日线接口未返回足够数据计算涨跌幅')
        current, previous = bars[-1], bars[-2]
        change = round(current.close - previous.close, 4)
        change_pct = round(change / previous.close * 100, 4) if previous.close else 0
        return {
            'day': current.time,
            'open': current.open,
            'high': current.high,
            'low': current.low,
            'price': current.close,
            'volume': current.volume,
            'prev_close': previous.close,
            'change': change,
            'change_pct': change_pct,
        }, stale

    def _series(self, symbol: str, weekly: bool = False) -> tuple[list[Candle], bool]:
        provider_symbol = self._provider_symbol(symbol)
        kind = 'weekly' if weekly else 'daily'
        key_name = 'Weekly Time Series' if weekly else 'Time Series (Daily)'
        def fetch():
            if weekly:
                response = self._request_json('TIME_SERIES_WEEKLY', provider_symbol)
            else:
                response = self._request_json('TIME_SERIES_DAILY', provider_symbol, {'outputsize': 'compact'})
            raw = response.get(key_name)
            if not isinstance(raw, dict) or not raw:
                raise HTTPException(404, '当前 API Key 或免费套餐不提供该周期历史行情')
            bars = []
            try:
                for stamp, values in raw.items():
                    day = date.fromisoformat(stamp)
                    bars.append(Candle(time=day.isoformat(), open=self._number_field(values, '1. open'), high=self._number_field(values, '2. high'), low=self._number_field(values, '3. low'), close=self._number_field(values, '4. close'), volume=self._number_field(values, '5. volume', integer=True)))
            except ValueError:
                raise HTTPException(502, '行情服务返回了无法识别的 K 线日期') from None
            bars.sort(key=lambda bar: bar.time)
            if any(bar.high < max(bar.open, bar.close) or bar.low > min(bar.open, bar.close) for bar in bars):
                raise HTTPException(502, '行情服务返回了不合法的 OHLC 数据')
            return bars
        return self._cached((kind, provider_symbol), fetch)

    def quote(self, symbol: str) -> Quote:
        symbol = normalize(symbol)
        quote, stale = self._quote_data(symbol)
        if quote['price'] <= 0 or quote['prev_close'] <= 0:
            raise HTTPException(502, '行情服务返回了无效的价格')
        if quote['high'] < max(quote['open'], quote['price']) or quote['low'] > min(quote['open'], quote['price']):
            raise HTTPException(502, '行情服务返回了不合法的 OHLC 报价')
        meta = self._stock_metadata(symbol)
        return Quote(**meta.model_dump(), price=quote['price'], change=quote['change'], change_pct=quote['change_pct'], open=quote['open'], prev_close=quote['prev_close'], high=quote['high'], low=quote['low'], volume=quote['volume'], turnover=None, pe=None, market_cap=None, is_mock=self.is_demo, is_stale=stale, data_source='alpha_vantage_demo' if self.is_demo else 'alpha_vantage', as_of=quote['day'])

    def history(self, symbol: str, period: Range) -> History:
        symbol = normalize(symbol)
        daily, daily_stale = self._series(symbol)
        quote, quote_stale = self._quote_data(symbol)
        if period == '1D':
            points = daily[-1:]
            stale = daily_stale or quote_stale
        else:
            day = quote['day']
            daily = [bar for bar in daily if bar.time <= day]
            latest = daily[-1]
            if period == '5D':
                points = daily[-5:]
                stale = quote_stale or daily_stale
            elif period == '1M':
                points = daily[-22:]
                stale = quote_stale or daily_stale
            else:
                weekly, weekly_stale = self._series(symbol, weekly=True)
                quote_day = date.fromisoformat(day)
                week_start = quote_day - timedelta(days=quote_day.weekday())
                completed = [bar for bar in weekly if date.fromisoformat(bar.time) - timedelta(days=date.fromisoformat(bar.time).weekday()) < week_start]
                current_week = [bar for bar in daily if date.fromisoformat(bar.time) >= week_start]
                if current_week:
                    points = completed + [Candle(time=day, open=current_week[0].open, high=max(bar.high for bar in current_week), low=min(bar.low for bar in current_week), close=latest.close, volume=sum(bar.volume for bar in current_week))]
                else:
                    points = completed + [latest]
                points = points[-52:]
                stale = quote_stale or daily_stale or weekly_stale
        if not points:
            raise HTTPException(404, '行情源没有返回所需周期的数据')
        return History(symbol=symbol, range=period, points=points, is_mock=self.is_demo, is_stale=stale, data_source='alpha_vantage_demo' if self.is_demo else 'alpha_vantage')
