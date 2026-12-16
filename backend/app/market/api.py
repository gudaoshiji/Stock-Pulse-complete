from datetime import date
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .indicators import features, compare, aggregate
from .source import resolve
from .store import history, Unavailable

router = APIRouter(prefix="/api/v1/market", tags=["A股历史行情"])


class Bar(BaseModel):
    date: date
    open: float
    close: float
    high: float
    low: float
    volume: int
    amount: float | None
    turnover: float | None
    prev_close: float | None
    change: float | None
    change_pct: float | None
    amplitude: float | None
    ma5: float | None
    ma10: float | None
    ma20: float | None
    ma60: float | None
    dif: float | None
    dea: float | None
    macd: float | None
    rsi14: float | None
    boll_upper: float | None
    boll_mid: float | None
    boll_lower: float | None
    volume_ma5: float | None
    volume_ma10: float | None
    return5: float | None
    return20: float | None
    volume_ratio: float | None
    volume_spike: bool | None
    ma_cross: Literal["golden","death","none"] | None
    macd_cross: Literal["golden","death","none"] | None


class Daily(BaseModel):
    security_id: str
    name: str
    fetched_at: str
    last_day: date
    status: Literal["cache", "network", "stale"]
    source: str = "腾讯证券"
    adjustment: str = "不复权"
    timezone: str = "Asia/Shanghai"
    volume_unit: str = "股"
    amount_unit: str = "元"
    period: Literal["day","week","month"]
    bars: list[Bar]


@router.get("/{symbol}/daily", response_model=Daily)
def daily(symbol: str, start: date | None = None, end: date | None = None, refresh: bool = False,
          period: Literal["day","week","month"] = "day"):
    if start and end and start > end:
        raise HTTPException(422, "开始日期不得晚于结束日期")
    try:
        code, identity = resolve(symbol)
        meta, status, raw = history(code, identity, refresh)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Unavailable as exc:
        raise HTTPException(503, str(exc)) from exc
    # Warm up using prior history, never using subsequent bars for the requested day.
    if end:
        raw = [b for b in raw if b["date"] <= end.isoformat()]
    if period != "day":
        raw = list(aggregate(raw, period))
    bars = [b for b in features(raw) if not start or b["date"] >= start.isoformat()]
    return dict(**meta, period=period, status=status, bars=bars)


class Comparison(BaseModel):
    start: date
    end: date
    stock_pct: float
    index_pct: float
    excess_pp: float


class Benchmark(BaseModel):
    security_id: str
    benchmark_id: str
    source: str = "腾讯证券"
    status: str
    stock_status: str
    fetched_at: str
    returns: dict[str, Comparison | None]


@router.get("/{symbol}/benchmark", response_model=Benchmark)
def benchmark(symbol: str, refresh: bool = False):
    try:
        code, identity = resolve(symbol)
        _, stock_status, bars = history(code, identity)
        meta, status, index = history("sh000300", "INDEX:SSE:000300", refresh)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Unavailable as exc:
        raise HTTPException(503, "无法获取同期基准") from exc
    return dict(security_id=identity, benchmark_id=meta["security_id"], status=status,
                stock_status=stock_status, fetched_at=meta["fetched_at"],
                returns={str(n): compare(bars,index,n) for n in (5,20,60,120,250)})
