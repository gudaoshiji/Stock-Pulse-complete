from typing import Literal
from pydantic import BaseModel

Range = Literal['1D', '5D', '1M', '1Y']

class Stock(BaseModel):
    symbol: str
    name: str
    market: str
    exchange: str
    currency: str
    is_index: bool = False

class Quote(Stock):
    price: float
    change: float
    change_pct: float
    open: float
    prev_close: float
    high: float
    low: float
    volume: int
    turnover: float
    pe: float | None = None
    market_cap: float | None = None
    is_mock: bool = True
    as_of: str

class Candle(BaseModel):
    time: str
    open: float
    high: float
    low: float
    close: float
    volume: int

class History(BaseModel):
    symbol: str
    range: Range
    points: list[Candle]
    is_mock: bool = True

class SearchResult(BaseModel):
    items: list[Stock]
