from datetime import date
from math import isclose

import httpx
import pytest
from fastapi import HTTPException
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


def test_comparison_series_starts_both_at_zero(monkeypatch):
    import backend.app.market.api as market_api
    stock=series(8)
    index=[dict(b,close=100+i*.5) for i,b in enumerate(stock)]
    def history(symbol, identity, refresh=False):
        rows=index if identity.startswith('INDEX') else stock
        return dict(security_id=identity,name='测试',fetched_at='2026-12-17T16:00:00+08:00'), 'cache', rows
    monkeypatch.setattr(market_api,'history',history)
    result=market_api.comparison_series('600519',sessions=5)
    assert result['points'][0]['stock_pct']==result['points'][0]['index_pct']==0
    assert len(result['points'])==6 and result['start']==stock[-6]['date']
    assert result['excess_pp']==pytest.approx(result['stock_pct']-result['index_pct'])


def test_event_review_actual_calendar_windows_and_not_due(monkeypatch):
    import backend.app.market.api as market_api
    stock=series(35)
    stock[28]['date']='2026-12-14';stock[29]['date']='2026-12-15';stock[30]['date']='2026-12-16';stock[31]['date']='2026-12-17'
    for i,b in enumerate(stock):
        b.update(date=(date(2026,11,2)+__import__('datetime').timedelta(days=i)).isoformat(),
                 volume=100+i,close=100+i,open=100+i,high=101+i,low=99+i,
                 amount=(100+i)*1000)
    stock[28].update(date='2026-12-14',close=1539.8,open=1540,high=1550,low=1530,volume=300,amount=0)
    stock[29].update(date='2026-12-15');stock[30].update(date='2026-12-16')
    stock[31].update(date='2026-12-17',close=1512,open=1508,high=1524.1,low=1506.06,volume=400)
    stock[32]['date']='2026-12-18';stock[33]['date']='2026-12-21';stock[34]['date']='2026-12-22'
    index=[dict(b,close=3900+i*3) for i,b in enumerate(stock)]
    index[28]['close']=3998.25;index[31]['close']=3992.54
    def history(symbol,identity,refresh=False):
        rows=index if identity.startswith('INDEX') else stock
        return dict(security_id=identity,name='测试',fetched_at='2026-12-17T17:00:00+08:00'), 'cache', rows
    monkeypatch.setattr(market_api,'history',history)
    result=market_api.event_review('600519',date(2026,12,14))
    t3=result['windows'][1]
    assert t3['target_date']=='2026-12-17'
    assert t3['stock_pct']==pytest.approx((1512/1539.8-1)*100)
    assert t3['index_pct']==pytest.approx((3992.54/3998.25-1)*100)
    assert t3['excess_pp']==pytest.approx(t3['stock_pct']-t3['index_pct'])
    prior_stock,prior_index=stock,index
    stock,index=stock[:32],index[:32]
    recent=market_api.event_review('600519',date(2026,12,17))
    assert all(row['status']=='not_due' for row in recent['windows'])
    stock,index=prior_stock,prior_index


def test_event_review_missing_benchmark_is_unavailable(monkeypatch):
    import backend.app.market.api as market_api
    stock=series(30)
    def history(symbol,identity,refresh=False):
        rows=[] if identity.startswith('INDEX') else stock
        return dict(security_id=identity,name='测试',fetched_at='2026-12-17T16:00:00+08:00'), 'cache', rows
    monkeypatch.setattr(market_api,'history',history)
    with pytest.raises(HTTPException) as exc:
        market_api.event_review('600519',date.fromisoformat(stock[20]['date']))
    assert exc.value.status_code==503


def test_event_review_outside_local_history_reports_insufficient(monkeypatch):
    import backend.app.market.api as market_api
    stock=series(30)
    index=[dict(b) for b in stock]
    def history(symbol,identity,refresh=False):
        rows=index if identity.startswith('INDEX') else stock
        return dict(security_id=identity,name='测试',fetched_at='2026-12-17T16:00:00+08:00'), 'cache', rows
    monkeypatch.setattr(market_api,'history',history)
    event_day=date.fromisoformat(stock[0]['date'])-__import__('datetime').timedelta(days=1)
    with pytest.raises(HTTPException) as exc:
        market_api.event_review('600519',event_day)
    assert exc.value.status_code==404 and '数据不足' in exc.value.detail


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
