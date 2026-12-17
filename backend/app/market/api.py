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


class RelativePoint(BaseModel):
    date: date
    stock_pct: float
    index_pct: float


class ComparisonSeries(BaseModel):
    security_id: str
    benchmark_id: str
    name: str
    start: date
    end: date
    status: str
    stock_status: str
    fetched_at: str
    points: list[RelativePoint]
    stock_pct: float
    index_pct: float
    excess_pp: float


class EventWindow(BaseModel):
    window: int
    target_date: date | None
    status: Literal["available", "not_due", "insufficient", "missing"]
    stock_pct: float | None
    index_pct: float | None
    excess_pp: float | None


class EventReview(BaseModel):
    security_id: str
    benchmark_id: str
    event_date: date
    source: str = "腾讯证券"
    status: str
    fetched_at: str
    bar: Bar | None
    index_close: float | None
    index_change_pct: float | None
    excess_pp: float | None
    volume_avg_20d: float | None
    volume_ratio_20d: float | None
    windows: list[EventWindow]
    current_last_day: date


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


@router.get("/{symbol}/comparison", response_model=ComparisonSeries)
def comparison_series(symbol: str, sessions: int = 125, refresh: bool = False):
    if sessions < 0 or sessions > 640:
        raise HTTPException(422, "区间须为0至640个交易日")
    try:
        code, identity = resolve(symbol)
        stock_meta, stock_status, stock = history(code, identity, refresh)
        index_meta, index_status, index = history("sh000300", "INDEX:SSE:000300", refresh)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Unavailable as exc:
        raise HTTPException(503, "沪深300数据暂不可用") from exc
    indexes = {row["date"]: row["close"] for row in index}
    matched = [row for row in stock if row["date"] in indexes]
    matched = matched[-(sessions + 1):] if sessions else matched
    if len(matched) < 2:
        raise HTTPException(503, "没有足够的同期交易日数据")
    first, last = matched[0], matched[-1]
    p0, i0 = first["close"], indexes[first["date"]]
    points = [dict(date=row["date"], stock_pct=(row["close"]/p0-1)*100,
                   index_pct=(indexes[row["date"]]/i0-1)*100) for row in matched]
    sp, ip = points[-1]["stock_pct"], points[-1]["index_pct"]
    return dict(security_id=identity, benchmark_id=index_meta["security_id"], name=stock_meta["name"],
                start=first["date"], end=last["date"], status=index_status,
                stock_status=stock_status, fetched_at=index_meta["fetched_at"], points=points,
                stock_pct=sp, index_pct=ip, excess_pp=sp-ip)


@router.get("/{symbol}/events/{event_date}", response_model=EventReview)
def event_review(symbol: str, event_date: date):
    """Post-event outcomes are hindsight-only and are not part of technical feature rows."""
    try:
        code, identity = resolve(symbol)
        meta, status, raw = history(code, identity)
        index_meta, index_status, index = history("sh000300", "INDEX:SSE:000300")
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Unavailable as exc:
        raise HTTPException(503, "事件附近行情暂不可用") from exc
    stock_features = list(features(raw))
    stocks = {row["date"]: row for row in stock_features}
    indexes = {row["date"]: row for row in features(index)}
    row = stocks.get(event_date.isoformat())
    if row is None:
        if raw and event_date.isoformat() < raw[0]["date"]:
            raise HTTPException(404, "事件日期早于本地行情窗口，复盘数据不足")
        raise HTTPException(404, "事件关联交易日尚无已收盘行情")
    trading_dates = sorted(stocks)
    try:
        position = trading_dates.index(event_date.isoformat())
    except ValueError as exc:
        raise HTTPException(503, "事件日缺少个股日线") from exc
    if event_date.isoformat() not in indexes:
        raise HTTPException(503, "事件日缺少同期沪深300数据")
    baseline = indexes[event_date.isoformat()]
    day_return = (baseline["change_pct"] if baseline["change_pct"] is not None else None)
    excess = row["change_pct"]-day_return if day_return is not None else None
    event_pos = next(i for i,b in enumerate(raw) if b["date"] == event_date.isoformat())
    prior = raw[max(0, event_pos-20):event_pos]
    volume_avg = sum(b["volume"] for b in prior)/20 if len(prior) == 20 else None
    volume_ratio = row["volume"]/volume_avg if volume_avg else None
    windows = []
    for n in (1,3,5,10):
        target_pos = position+n
        if target_pos >= len(trading_dates):
            state = "not_due"
            windows.append(dict(window=n,target_date=None,status=state,stock_pct=None,index_pct=None,excess_pp=None))
            continue
        target_day = trading_dates[target_pos]
        if target_day not in indexes:
            windows.append(dict(window=n,target_date=target_day,status="missing",stock_pct=None,index_pct=None,excess_pp=None))
            continue
        s1, i1 = stocks[target_day], indexes[target_day]
        r_stock=(s1["close"]/row["close"]-1)*100
        r_index=(i1["close"]/baseline["close"]-1)*100
        windows.append(dict(window=n,target_date=target_day,status="available",stock_pct=r_stock,
                            index_pct=r_index,excess_pp=r_stock-r_index))
    return dict(security_id=identity,benchmark_id=index_meta["security_id"],event_date=event_date,
                status="stale" if "stale" in (status,index_status) else "cache",
                fetched_at=max(meta["fetched_at"],index_meta["fetched_at"]),bar=row,
                index_close=baseline["close"],index_change_pct=day_return,excess_pp=excess,
                volume_avg_20d=volume_avg,volume_ratio_20d=volume_ratio,
                windows=windows,current_last_day=trading_dates[-1])
