from datetime import date
from math import isclose

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.market import store
from backend.app.market.indicators import features
from backend.app.market.source import parse, resolve


def series(n):
    return [dict(date=f"2025-{i//28+1:02}-{i%28+1:02}", open=i+1., close=i+1.,
                 high=i+1., low=i+1., volume=100, amount=100*(i+1), turnover=None)
            for i in range(n)]


def test_windows_and_no_lookahead():
    bars = series(90)
    values = list(features(bars))
    assert list(features(bars[:42])) == values[:42]
    for n in [5, 10, 20, 60]:
        assert values[n-2][f"ma{n}"] is None
        assert values[n-1][f"ma{n}"] == (n+1)/2
    assert values[24]["dif"] is None and values[25]["dif"] == 7
    assert values[32]["dea"] is values[32]["macd"] is None
    assert values[33]["dea"] == 7 and values[33]["macd"] == 0
    bars[34]["close"] += 10
    last = list(features(bars[:35]))[-1]
    assert isclose(last["macd"], 2*.8*10*(2/13-2/27), abs_tol=1e-6)


@pytest.mark.parametrize("code", ["SH000001", "600519.SZ", "AAPL", "920002", "00700", "000300.SH"])
def test_identity(code):
    with pytest.raises(ValueError):
        resolve(code)


def test_parse_units_and_integrity():
    row = ["2026-12-16", "10", "11", "12", "9", "100", {}, "0.23", "10.5"]
    def read(s, r):
        return parse({"code":0, "data":{s:{"qt":{s:["1", "测试", s[2:]]}, "day":[r,r]}}},
                     s, date(2026,12,16))[1]
    bars = read("sh600519", row)
    assert len(bars) == 1 and bars[0]["volume"] == 10000
    assert bars[0]["amount"] == 105000 and bars[0]["turnover"] == .23
    row[5] = "10000"
    assert read("sh688981", row) == bars
    with pytest.raises(ValueError):
        read("sh600519", row)
    for value in ("nan", "inf", "-1", "15"):
        with pytest.raises(ValueError):
            read("sh688981", [*row[:2], value, *row[3:]])


def test_incremental_cache_and_outage(tmp_path, monkeypatch):
    monkeypatch.setenv("MARKET_DB", str(tmp_path / "bars.db"))
    calls = []
    def fetch(symbol, count, through):
        calls.append(count)
        if len(calls)>2:
            raise httpx.ConnectError("offline")
        return "测试", series(20+len(calls))
    monkeypatch.setattr(store, "download", fetch)
    client = TestClient(app)
    url = "/api/v1/market/600519/daily"
    assert client.get(url).json()["status"] == "network"
    cached = client.get(url+"?start=2025-01-20&end=2025-01-20").json()
    assert cached["status"] == "cache" and len(cached["bars"]) == 1
    assert cached["bars"][0]["ma20"] == 10.5
    assert client.get(url+"?refresh=true").json()["bars"][-1]["close"] == 22
    assert len(calls) == 2
    stale = client.get(url+"?refresh=true").json()
    assert stale["status"] == "stale" and len(stale["bars"]) == 22
    assert client.get("/api/v1/market/000001/daily").status_code == 503
    assert client.get(url+"?start=2025-02-01&end=2025-01-01").status_code == 422


def test_extended_features_and_spike():
    bars = series(40)
    bars[20]["volume"] = 200
    x = list(features(bars))
    assert x[13]["rsi14"] is None and x[14]["rsi14"] == 100
    assert x[19]["boll_upper"] == pytest.approx(10.5+2*(399/12)**.5)
    assert x[19]["return20"] is None and x[20]["return20"] == 2000
    assert x[20]["volume_spike"] and x[20]["volume_ma5"] == 120
    assert x[20]["volume_ma10"] == 110 and x[20]["volume_ratio"] == 2
    flat = [dict(b,close=1.) for b in bars]
    flat[-1]["close"] = 2.
    y = list(features(flat))
    assert y[-2]["rsi14"] is None
    assert y[-1]["ma_cross"] == y[-1]["macd_cross"] == "golden"
    flat[-1]["close"] = .5
    assert list(features(flat))[-1]["macd_cross"] == "death"


def test_compare_same_dates_only():
    from backend.app.market.indicators import compare
    bars = series(21)
    idx = [dict(b,close=42.) for b in bars]
    assert compare(bars, idx, 20)["excess_pp"] == 2000
    assert compare(bars, idx[1:], 20) is None
    assert compare(bars, idx[:-1], 5) is None
    assert compare(bars, idx, 21) is None


def test_rollups_cut_at_end_and_recompute(monkeypatch, tmp_path):
    monkeypatch.setenv("MARKET_DB", str(tmp_path / "market.db"))
    monkeypatch.setattr(store, "download", lambda *args: ("测试",series(60)))
    client = TestClient(app)
    url = "/api/v1/market/600519/daily?period="
    bars = client.get(url+"week&end=2025-01-03").json()["bars"]
    assert len(bars)==1 and bars[0]["volume"]==300 and bars[0]["close"]==3
    assert bars[0]["ma5"] is None and bars[0]["date"]=="2025-01-03"
    bars = client.get(url+"month").json()["bars"]
    assert len(bars)==3 and bars[1]["open"]==29 and bars[1]["high"]==56
    assert bars[2]["amount"]==sum(x["amount"] for x in series(60)[56:])


def test_read_snapshot_does_not_block_refresh(monkeypatch, tmp_path):
    import sqlite3
    from contextlib import closing
    path=tmp_path/"market.db"
    monkeypatch.setenv("MARKET_DB",str(path))
    monkeypatch.setattr(store, "download",lambda *args:("A",series(10)))
    args=resolve("600519")
    store.history(*args)
    with closing(sqlite3.connect(path)) as reader:
        cursor=reader.execute("select * from tx_daily_raw")
        assert cursor.fetchone()
        monkeypatch.setattr(store, "download",lambda *args:("A",series(11)))
        assert len(store.history(*args,refresh=True)[2])==11
        assert len(cursor.fetchall())==9


def test_db_error_is_controlled(tmp_path, monkeypatch):
    monkeypatch.setenv('MARKET_DB',str(tmp_path))
    client = TestClient(app)
    r = client.get('/api/v1/market/600519/daily')
    assert r.status_code==503 and '数据库' in r.json()['detail']
