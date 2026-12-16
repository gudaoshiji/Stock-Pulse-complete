"""Tencent daily unadjusted bars. No silent switches of source or adjustment."""
from datetime import date
import math
import re

import httpx

from ..intel.processing import identify_security, parse_security_query

URL = "https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get"


def resolve(raw):
    code, hint = parse_security_query(raw)
    market, exchange, identity = identify_security(code)
    if not re.fullmatch(r"(?:60[0135]|68[89]|00[0123]|30[01])[0-9]{3}", code):
        raise ValueError("请输入沪深 A 股六位代码")
    if hint and exchange != hint:
        raise ValueError("代码与交易所不一致")
    symbol = ("sh" if exchange == "SSE" else "sz") + code
    return symbol, identity


def number(raw):
    if isinstance(raw, bool):
        raise ValueError("invalid number")
    value = float(raw)
    if not math.isfinite(value) or not 0 <= value <= 1e15:
        raise ValueError("invalid number")
    return value


def parse(payload, symbol, through):
    if payload["code"] != 0:
        raise ValueError("provider error")
    data = payload["data"][symbol]
    quote = data["qt"][symbol]
    if quote[2] != symbol[2:] or not isinstance(quote[1], str) or not quote[1].strip():
        raise ValueError("security mismatch")
    # The provider reports whole shares on STAR and rounded lots elsewhere.
    multiplier = 1 if symbol.startswith(("sh688", "sh689")) else 100
    items = {}
    for row in data["day"]:
        day = date.fromisoformat(row[0])
        if day > through:
            continue
        o, c, h, low, vol = map(number, row[1:6])
        if day.weekday() >= 5 or not (0 < low <= min(o,c) <= max(o,c) <= h):
            raise ValueError("invalid OHLC/date")
        shares = vol * multiplier
        if not shares.is_integer() or shares > 1e15:
            raise ValueError("invalid volume")
        turnover, amount = [number(row[i]) if len(row)>i and row[i] not in ("", "-", None) else None
                            for i in (7, 8)]
        if amount is not None:
            amount = round(amount * 10000, 2)
            # Allow source rounding of lots, amount and prices; index points aren't prices.
            tolerance = h*multiplier + shares*.01 + 100
            if symbol != "sh000300" and amount and not low*shares-tolerance <= amount <= h*shares+tolerance:
                raise ValueError("inconsistent volume and amount")
        key = day.isoformat()
        bar = dict(date=key, open=o, close=c, high=h, low=low, volume=int(shares),
                   amount=amount, turnover=turnover)
        if key in items and items[key] != bar:
            raise ValueError("conflicting date")
        items[key] = bar
    if not items:
        raise ValueError("no completed bars")
    return "".join(quote[1].split()), [items[k] for k in sorted(items)]


def download(symbol, count, through):
    response = httpx.get(URL, params={"param": f"{symbol},day,,,{count},"},
                         timeout=httpx.Timeout(6, connect=3))
    response.raise_for_status()
    return parse(response.json(), symbol, through)
