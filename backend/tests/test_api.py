import pytest
from fastapi.testclient import TestClient
from backend.app.main import app

client=TestClient(app)

def test_health():
    assert client.get('/api/v1/health').json()['data_source']=='mock'

def test_search():
    assert client.get('/api/v1/stocks/search',params={'q':'苹果'}).json()['items'][0]['symbol']=='AAPL'
    assert client.get('/api/v1/stocks/search',params={'q':'yingweida'}).json()['items'][0]['symbol']=='NVDA'
    assert client.get('/api/v1/stocks/search',params={'q':'nonehere'}).json()['items']==[]

@pytest.mark.parametrize('symbol',['AAPL','NVDA','TSLA','MSFT','SZ399001','SH000001','00700.HK','600519'])
def test_consistency(symbol):
    q=client.get(f'/api/v1/stocks/{symbol}/quote').json()
    assert q['is_mock'] and q['symbol']==symbol
    assert q['change']==pytest.approx(q['price']-q['prev_close'],abs=.011)
    assert q['change_pct']==pytest.approx(q['change']/q['prev_close']*100,abs=.011)
    for period in ['1D','5D','1M','1Y']:
        h=client.get(f'/api/v1/stocks/{symbol}/history',params={'range':period}).json()
        bars=h['points']; assert h['is_mock'] and bars[-1]['close']==q['price']
        assert all(a['time']<b['time'] for a,b in zip(bars,bars[1:]))
        assert all(b['low']<=min(b['open'],b['close'])<=max(b['open'],b['close'])<=b['high'] and b['volume']>0 for b in bars)
        if period=='1D':
            assert q['open']==bars[0]['open'] and q['high']==max(b['high'] for b in bars) and q['low']==min(b['low'] for b in bars) and q['volume']==sum(b['volume'] for b in bars)

def test_invalid():
    assert client.get('/api/v1/stocks/BAD!/quote').status_code==400
    assert client.get('/api/v1/stocks/ZZZZ/quote').status_code==404
    assert client.get('/api/v1/stocks/AAPL/history?range=3M').status_code==422
    assert client.get('/api/v1/stocks/zzzz/quote').status_code==404

def test_alias_and_repeat():
    a=client.get('/api/v1/stocks/aapl/quote').json();b=client.get('/api/v1/stocks/AAPL/quote').json()
    assert a==b
    assert client.get('/api/v1/stocks/700.HK/quote').json()['symbol']=='00700.HK'
    assert a['price']!=client.get('/api/v1/stocks/NVDA/quote').json()['price']

def test_static():
    assert 'Stock Pulse' in client.get('/').text
    assert client.get('/src/app.js').status_code==200
    assert client.get('/openapi.json').status_code==200
    assert client.get('/api/unknown').status_code==404
