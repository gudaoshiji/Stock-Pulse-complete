import json
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from urllib.error import HTTPError, URLError

from backend.app.real_data import AlphaVantageAdapter
from backend.app import main


def daily_payload():
    return {'Time Series (Daily)': {
        '2026-11-30': {'1. open': '245', '2. high': '246', '3. low': '240', '4. close': '245.24', '5. volume': '1000'},
        '2026-12-01': {'1. open': '244.11', '2. high': '247.12', '3. low': '243.57', '4. close': '246.54', '5. volume': '3471635'},
    }}


def symbol_search_payload():
    return {'bestMatches': [{
        '1. symbol': 'GOOG',
        '2. name': 'Alphabet Inc.',
        '3. type': 'Equity',
        '4. region': 'United States',
        '8. currency': 'USD',
        '9. matchScore': '0.9000',
    }]}


def weekly_payload():
    return {'Weekly Time Series': {
        '2026-11-27': {'1. open': '230', '2. high': '246', '3. low': '228', '4. close': '245.24', '5. volume': '5000'},
        '2026-12-04': {'1. open': '244.11', '2. high': '247.12', '3. low': '243.57', '4. close': '246.54', '5. volume': '3471635'},
    }}


def configured_adapter(monkeypatch):
    monkeypatch.setenv('ALPHA_VANTAGE_API_KEY', 'test-key')
    monkeypatch.setenv('ALPHA_VANTAGE_SYMBOL_MAP', '{"IBM":"IBM"}')
    return AlphaVantageAdapter()


def test_quote_maps_provider_fields_and_marks_source(monkeypatch):
    adapter = configured_adapter(monkeypatch)
    adapter._request_json = lambda function, symbol, parameters=None: daily_payload()

    quote = adapter.quote('IBM')

    assert quote.symbol == 'IBM'
    assert quote.price == 246.54
    assert quote.change_pct == pytest.approx(0.5301, abs=0.0001)
    assert quote.as_of == '2026-12-01'
    assert quote.is_mock is False
    assert quote.is_stale is False
    assert quote.turnover is None
    assert quote.market_cap is None


def test_quote_is_derived_from_free_daily_history(monkeypatch):
    adapter = configured_adapter(monkeypatch)
    calls = []
    adapter._request_json = lambda function, symbol, parameters=None: calls.append((function, parameters)) or daily_payload()

    quote = adapter.quote('IBM')

    assert calls == [('TIME_SERIES_DAILY', {'outputsize': 'compact'})]
    assert quote.price == 246.54
    assert quote.prev_close == 245.24
    assert quote.change == 1.3
    assert quote.change_pct == pytest.approx(0.5301, abs=0.0001)


def test_daily_series_request_uses_compact_free_response(monkeypatch):
    adapter = configured_adapter(monkeypatch)

    class Response:
        status = 200
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return None
        def read(self, size):
            return json.dumps(daily_payload()).encode()

    class Opener:
        def open(self, request, timeout):
            query = parse_qs(urlparse(request.full_url).query)
            assert query['function'] == ['TIME_SERIES_DAILY']
            assert query['symbol'] == ['IBM']
            assert query['outputsize'] == ['compact']
            return Response()

    adapter.opener = Opener()
    bars, stale = adapter._series('IBM')

    assert len(bars) == 2
    assert bars[-1].close == 246.54
    assert not stale


def test_quote_and_history_share_one_daily_request(monkeypatch):
    adapter = configured_adapter(monkeypatch)
    functions = []
    def request(function, symbol, parameters=None):
        functions.append(function)
        return daily_payload()
    adapter._request_json = request

    quote = adapter.quote('IBM')
    history = adapter.history('IBM', '5D')

    assert functions == ['TIME_SERIES_DAILY']
    assert history.points[-1].close == quote.price


def test_daily_parser_identifies_invalid_provider_field(monkeypatch):
    adapter = configured_adapter(monkeypatch)
    payload = daily_payload()
    del payload['Time Series (Daily)']['2026-12-01']['5. volume']
    adapter._request_json = lambda function, symbol, parameters=None: payload

    with pytest.raises(HTTPException) as error:
        adapter.quote('IBM')

    assert error.value.status_code == 502
    assert '5. volume' in error.value.detail
    assert 'API Key' not in error.value.detail


def test_provider_demo_credentials_are_marked_as_demo_data(monkeypatch):
    monkeypatch.setenv('ALPHA_VANTAGE_API_KEY', 'demo')
    monkeypatch.setenv('ALPHA_VANTAGE_SYMBOL_MAP', '{"IBM":"IBM"}')
    adapter = AlphaVantageAdapter()
    adapter._request_json = lambda function, symbol, parameters=None: daily_payload()

    quote = adapter.quote('IBM')
    history = adapter.history('IBM', '1D')

    assert quote.is_mock is True
    assert quote.data_source == 'alpha_vantage_demo'
    assert history.is_mock is True
    assert history.data_source == 'alpha_vantage_demo'


@pytest.mark.parametrize('period,expected', [('1D', 1), ('5D', 2), ('1M', 2), ('1Y', 2)])
def test_history_is_ordered_and_ends_at_quote(monkeypatch, period, expected):
    adapter = configured_adapter(monkeypatch)
    responses = {
        'TIME_SERIES_DAILY': daily_payload(),
        'TIME_SERIES_WEEKLY': weekly_payload(),
    }
    adapter._request_json = lambda function, symbol, parameters=None: responses[function]

    history = adapter.history('IBM', period)

    assert len(history.points) == expected
    assert history.points[-1].close == 246.54
    assert history.points[-1].time == '2026-12-01'
    assert history.is_mock is False
    assert all(a.time < b.time for a, b in zip(history.points, history.points[1:]))
    assert all(bar.low <= min(bar.open, bar.close) <= max(bar.open, bar.close) <= bar.high for bar in history.points)


def test_quote_cache_and_stale_fallback(monkeypatch):
    adapter = configured_adapter(monkeypatch)
    calls = []
    adapter._request_json = lambda function, symbol, parameters=None: calls.append(symbol) or daily_payload()

    first, stale = adapter._quote_data('IBM')
    second, second_stale = adapter._quote_data('IBM')
    assert first == second
    assert not stale and not second_stale
    assert len(calls) == 1

    adapter.cache[('daily', 'IBM')].expires_at = 0
    adapter._request_json = lambda function, symbol, parameters=None: (_ for _ in ()).throw(HTTPException(502, 'network down'))
    cached, stale = adapter._quote_data('IBM')
    assert cached == first
    assert stale


def test_missing_key_does_not_fall_back_to_mock(monkeypatch):
    monkeypatch.delenv('ALPHA_VANTAGE_API_KEY', raising=False)
    monkeypatch.setenv('ALPHA_VANTAGE_SYMBOL_MAP', '{}')
    adapter = AlphaVantageAdapter()

    with pytest.raises(HTTPException) as error:
        adapter.quote('AAPL')

    assert error.value.status_code == 503
    assert 'API Key' in error.value.detail


def test_rate_limit_is_reported_without_mock_fallback(monkeypatch):
    adapter = configured_adapter(monkeypatch)

    class Response:
        status = 200
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return None
        def read(self, size):
            return json.dumps({'Note': 'API call frequency rate limit exceeded'}).encode()

    class Opener:
        def open(self, request, timeout):
            return Response()

    adapter.opener = Opener()
    with pytest.raises(HTTPException) as error:
        adapter._request_json('TIME_SERIES_DAILY', 'IBM')
    assert error.value.status_code == 429
    assert '频率限制' in error.value.detail


def test_provider_permission_error_is_reported_clearly(monkeypatch):
    adapter = configured_adapter(monkeypatch)

    class Opener:
        def open(self, request, timeout):
            raise HTTPError(request.full_url, 403, 'Forbidden', {}, None)

    adapter.opener = Opener()
    with pytest.raises(HTTPException) as error:
        adapter._request_json('TIME_SERIES_DAILY', 'IBM')

    assert error.value.status_code == 503
    assert 'API Key' in error.value.detail


def test_network_timeout_maps_to_service_error(monkeypatch):
    adapter = configured_adapter(monkeypatch)
    monkeypatch.setattr('backend.app.real_data.sleep', lambda seconds: None)

    class Opener:
        def open(self, request, timeout):
            raise URLError('proxy timeout')

    adapter.opener = Opener()
    with pytest.raises(HTTPException) as error:
        adapter._request_json('TIME_SERIES_DAILY', 'IBM')
    assert error.value.status_code == 502
    assert '代理' in error.value.detail


def test_proxy_is_read_from_environment(monkeypatch):
    monkeypatch.setenv('MARKET_DATA_PROXY', 'http://127.0.0.1:17890')
    adapter = configured_adapter(monkeypatch)
    assert adapter.proxy == 'http://127.0.0.1:17890'


def test_unmapped_catalog_symbol_is_not_sent_upstream(monkeypatch):
    adapter = configured_adapter(monkeypatch)
    called = False

    def request(*args):
        nonlocal called
        called = True
        raise AssertionError('unexpected provider request')

    adapter._request_json = request
    assert not adapter.supports('600519')
    with pytest.raises(HTTPException) as error:
        adapter.quote('600519')
    assert error.value.status_code == 422
    assert not called


def test_real_search_discovers_dynamic_symbol_and_maps_quote(monkeypatch):
    adapter = configured_adapter(monkeypatch)
    responses = {'SYMBOL_SEARCH': symbol_search_payload(), 'TIME_SERIES_DAILY': daily_payload()}
    adapter._request_json = lambda function, symbol, parameters=None: responses[function]

    results = adapter.search('GOOG')
    quote = adapter.quote('GOOG')

    assert results[0].symbol == 'GOOG'
    assert results[0].name == 'Alphabet Inc.'
    assert results[0].market == 'US'
    assert quote.symbol == 'GOOG'
    assert quote.price == 246.54
    assert quote.is_mock is False


def test_search_suggestions_do_not_call_provider_until_expanded(monkeypatch):
    adapter = configured_adapter(monkeypatch)
    called = False
    def request(function, symbol, parameters=None):
        nonlocal called
        called = True
        return symbol_search_payload()
    adapter._request_json = request

    assert adapter.search('GOOG', expand=False) == []
    assert not called
    assert adapter.search('GOOG', expand=True)[0].symbol == 'GOOG'
    assert called


def test_usage_stats_count_actual_requests_and_cache_hits(monkeypatch):
    adapter = configured_adapter(monkeypatch)

    class Response:
        status = 200
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return None
        def read(self, size):
            return json.dumps(daily_payload()).encode()

    class Opener:
        def open(self, request, timeout):
            return Response()

    adapter.opener = Opener()
    adapter._series('IBM')
    adapter._series('IBM')
    stats = adapter.usage_stats()

    assert stats['external_requests'] == 1
    assert stats['cache_misses'] == 1
    assert stats['cache_hits'] == 1
    assert stats['requests_by_function'] == {'TIME_SERIES_DAILY': 1}
    assert 'test-key' not in json.dumps(stats)
    assert 'api_key' not in stats


def test_opt_in_sqlite_cache_survives_adapter_restart(monkeypatch, tmp_path):
    monkeypatch.setenv('MARKET_DATA_PERSIST_CACHE', 'true')
    monkeypatch.setenv('MARKET_DATA_CACHE_PATH', str(tmp_path / 'market.sqlite3'))
    first = configured_adapter(monkeypatch)
    calls = []
    first._request_json = lambda function, symbol, parameters=None: calls.append(function) or daily_payload()
    first._series('IBM')

    second = configured_adapter(monkeypatch)
    second._request_json = lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError('unexpected external call'))
    bars, stale = second._series('IBM')

    assert len(bars) == 2
    assert not stale
    assert calls == ['TIME_SERIES_DAILY']
    assert second.usage_stats()['persistent_cache_enabled'] is True
    assert second.usage_stats()['persistent_cache_hits'] == 1


def test_real_mode_preserves_rest_contract_and_mock_mode(monkeypatch):
    adapter = configured_adapter(monkeypatch)
    responses = {'TIME_SERIES_DAILY': daily_payload()}
    functions = []
    adapter._request_json = lambda function, symbol, parameters=None: functions.append(function) or responses[function]
    monkeypatch.setattr(main, 'real_adapter', adapter)
    client = TestClient(main.app)

    search = client.get('/api/v1/stocks/search', params={'q': 'IBM', 'mode': 'real'})
    quote = client.get('/api/v1/stocks/IBM/quote', params={'mode': 'real'})
    history = client.get('/api/v1/stocks/IBM/history', params={'range': '1M', 'mode': 'real'})
    mock_quote = client.get('/api/v1/stocks/AAPL/quote', params={'mode': 'mock'})

    assert search.status_code == 200 and search.json()['items'][0]['symbol'] == 'IBM'
    assert quote.status_code == 200 and quote.json()['is_mock'] is False
    assert quote.json()['data_source'] == 'alpha_vantage'
    assert history.status_code == 200 and history.json()['is_mock'] is False
    assert history.json()['data_source'] == 'alpha_vantage'
    assert history.json()['points'][-1]['close'] == quote.json()['price']
    assert mock_quote.status_code == 200 and mock_quote.json()['is_mock'] is True
    assert functions == ['TIME_SERIES_DAILY']


def test_real_mode_failure_does_not_break_mock_mode(monkeypatch):
    adapter = configured_adapter(monkeypatch)
    adapter._request_json = lambda function, symbol, parameters=None: (_ for _ in ()).throw(HTTPException(502, 'provider unavailable'))
    monkeypatch.setattr(main, 'real_adapter', adapter)
    client = TestClient(main.app)

    real_quote = client.get('/api/v1/stocks/AAPL/quote', params={'mode': 'real'})
    mock_quote = client.get('/api/v1/stocks/AAPL/quote', params={'mode': 'mock'})

    assert real_quote.status_code == 502
    assert mock_quote.status_code == 200
    assert mock_quote.json()['is_mock'] is True


def test_real_search_route_returns_dynamic_provider_matches(monkeypatch):
    adapter = configured_adapter(monkeypatch)
    responses = {'SYMBOL_SEARCH': symbol_search_payload(), 'TIME_SERIES_DAILY': daily_payload()}
    adapter._request_json = lambda function, symbol, parameters=None: responses[function]
    monkeypatch.setattr(main, 'real_adapter', adapter)
    client = TestClient(main.app)

    search = client.get('/api/v1/stocks/search', params={'q': 'GOOG', 'mode': 'real'})
    quote = client.get('/api/v1/stocks/GOOG/quote', params={'mode': 'real'})

    assert search.status_code == 200
    assert search.json()['items'][0]['symbol'] == 'GOOG'
    assert search.json()['items'][0]['name'] == 'Alphabet Inc.'
    assert quote.status_code == 200
    assert quote.json()['symbol'] == 'GOOG'
    assert quote.json()['data_source'] == 'alpha_vantage'


def test_usage_stats_endpoint_is_aggregated_and_does_not_expose_credentials(monkeypatch):
    adapter = configured_adapter(monkeypatch)
    monkeypatch.setattr(main, 'real_adapter', adapter)
    client = TestClient(main.app)

    stats = client.get('/api/v1/market-data/stats', params={'mode': 'real'})

    assert stats.status_code == 200
    assert stats.json()['provider'] == 'alpha_vantage'
    assert stats.json()['scope'] == 'since_process_start'
    assert 'test-key' not in stats.text
    assert 'apikey' not in stats.text.casefold()
