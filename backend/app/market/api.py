from datetime import date
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .indicators import features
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
    bars: list[Bar]


@router.get("/{symbol}/daily", response_model=Daily)
def daily(symbol: str, start: date | None = None, end: date | None = None, refresh: bool = False):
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
    bars = [b for b in features(raw) if (not start or b["date"] >= start.isoformat())
            and (not end or b["date"] <= end.isoformat())]
    return dict(**meta, status=status, bars=bars)
