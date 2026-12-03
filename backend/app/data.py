"""Deterministic, fictional OHLCV series. No network or live market dependency."""
from datetime import date, datetime, time, timedelta
from functools import lru_cache
import hashlib
import random
from typing import Protocol
from .schemas import Stock, Quote, Candle, History, Range

# All prices, valuations and dates are illustrative, not actual market observations.
AS_OF = date(2026, 11, 27)
CATALOG = {
    'AAPL': ('苹果公司', 'US', 'NASDAQ', 'USD', 235, 32, 15_000_000_000, False, 'pingguo'),
    'IBM': ('IBM', 'US', 'NYSE', 'USD', 250, 30, 900_000_000, False, 'ibm'),
    'NVDA': ('英伟达', 'US', 'NASDAQ', 'USD', 145, 42, 24_000_000_000, False, 'yingweida'),
    'TSLA': ('特斯拉', 'US', 'NASDAQ', 'USD', 310, 65, 3_200_000_000, False, 'tesila'),
    'MSFT': ('微软', 'US', 'NASDAQ', 'USD', 420, 34, 7_400_000_000, False, 'weiruan'),
    'SZ399001': ('深证成指', 'CN', 'SZSE', 'CNY', 11200, None, None, True, 'shenzhengchengzhi'),
    'SH000001': ('上证指数', 'CN', 'SSE', 'CNY', 3400, None, None, True, 'shangzhengzhishu'),
    '00700.HK': ('腾讯控股', 'HK', 'HKEX', 'HKD', 410, 21, 9_200_000_000, False, 'tengxunkonggu'),
    '600519': ('贵州茅台', 'CN', 'SSE', 'CNY', 1450, 24, 1_260_000_000, False, 'guizhoumaotai'),
}
ALIASES = {'700.HK':'00700.HK','000001.SH':'SH000001','399001.SZ':'SZ399001','600519.SH':'600519'}

def normalize(symbol: str) -> str:
    symbol = symbol.strip().upper()
    return ALIASES.get(symbol, symbol)

def stock(symbol: str) -> Stock:
    name, market, exchange, currency, _, _, _, index, _ = CATALOG[symbol]
    return Stock(symbol=symbol, name=name, market=market, exchange=exchange, currency=currency, is_index=index)

def rng(symbol: str, suffix: str) -> random.Random:
    return random.Random(int.from_bytes(hashlib.sha256(f'{symbol}:{suffix}'.encode()).digest()[:8], 'big'))

def round_price(x):
    return round(max(.01, x), 2)

def sessions(n=252):
    day = AS_OF
    days = []
    while len(days) < n:
        if day.weekday() < 5:
            days.append(day)
        day -= timedelta(days=1)
    return list(reversed(days))

def intraday(symbol: str, day: date, previous: float) -> tuple[Candle, ...]:
    r = rng(symbol, day.isoformat())
    market = CATALOG[symbol][1]
    starts = ([time(9,30), time(13,0)] if market in ('CN','HK') else [time(9,30)])
    lengths = ([24,24] if market == 'CN' else [30,36] if market == 'HK' else [78])
    opening = round_price(previous * (1+r.uniform(-.012,.012)))
    last = opening
    result = []
    drift = r.uniform(-.00035,.00055)
    for start, length in zip(starts,lengths):
        for i in range(length):
            t = datetime.combine(day,start)+timedelta(minutes=5*i)
            close = round_price(last*(1+drift+r.gauss(0,.0017)))
            high = round_price(max(last,close)*(1+r.uniform(0,.0014)))
            low = round_price(min(last,close)*(1-r.uniform(0,.0014)))
            result.append(Candle(time=t.isoformat(timespec='minutes'),open=last,high=high,low=low,close=close,volume=r.randint(45_000,480_000)))
            last = close
    return tuple(result)

@lru_cache(maxsize=8)
def dataset(symbol: str):
    previous = float(CATALOG[symbol][4]); daily = []; last_five = []; final = ()
    for day in sessions():
        bars = intraday(symbol,day,previous)
        daily.append(Candle(time=day.isoformat(),open=bars[0].open,high=max(b.high for b in bars),low=min(b.low for b in bars),close=bars[-1].close,volume=sum(b.volume for b in bars)))
        previous = bars[-1].close
        last_five = (last_five+[bars])[-5:]
        final = bars
    return tuple(daily), tuple(b for group in last_five for b in group), final

class DataAdapter(Protocol):
    def search(self, query: str) -> list[Stock]: ...
    def quote(self, symbol: str) -> Quote: ...
    def history(self, symbol: str, period: Range) -> History: ...

class MockDataAdapter:
    def search(self, query: str) -> list[Stock]:
        q = query.strip().casefold()
        alias = normalize(query)
        return [stock(s) for s, row in CATALOG.items() if not q or q in s.casefold() or q in row[0].casefold() or q in row[-1] or s == alias]

    def quote(self, symbol: str) -> Quote:
        daily, _, intraday_points = dataset(symbol)
        current, prev = daily[-1], daily[-2]
        change = round(current.close - prev.close,2)
        pe, shares = CATALOG[symbol][5:7]
        return Quote(**stock(symbol).model_dump(), price=current.close, change=change, change_pct=round(change/prev.close*100,2), open=current.open, prev_close=prev.close, high=current.high, low=current.low, volume=current.volume, turnover=round(sum(b.close*b.volume for b in intraday_points),2), pe=pe, market_cap=round(current.close*shares,2) if shares else None, as_of=intraday_points[-1].time)

    def history(self, symbol: str, period: Range) -> History:
        daily, five, today = dataset(symbol)
        points = {'1D':today,'5D':five,'1M':daily[-22:],'1Y':daily}[period]
        return History(symbol=symbol,range=period,points=list(points))
