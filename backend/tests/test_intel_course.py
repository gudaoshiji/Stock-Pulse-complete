"""Deterministic fixtures test behavior, not external source availability."""
import asyncio
import sqlite3
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from backend.app.intel.adapter import CNINFOAdapter
from backend.app.intel.content_store import ContentStore
from backend.app.intel.juflow_adapter import JuFlowPageAdapter
from backend.app.intel.models import IntelContent
from backend.app.intel.processing import (classify, clean_content, normalize_code, normalize_time, quality_status)
from backend.app.main import app
from backend.app.intel import api as intel_api


def sample(**changes):
    value = IntelContent(source_item_id='fixture-1', stock_code='600519', company_name='测试公司',
        source='fixture', title='回购进展', raw_content='回购 10 万股，金额 100 万元。不构成投资建议。',
        clean_content='回购 10 万股，金额 100 万元。不构成投资建议。', url='https://example.invalid/1',
        published_at='2026-12-01', fetched_at='2026-12-07T00:00:00+00:00', parse_status='extracted')
    return replace(value, **changes)


@pytest.mark.parametrize('code', ['600519', 'SH600519', '600519.SH', ' sh600519 ', 'SZ300750', '300750.SZ'])
def test_normalize_security_code(code):
    assert normalize_code(code) == ('300750' if '300750' in code else '600519')


def test_time_precision_and_missing_time():
    assert normalize_time('3月23日') == (None, 'unknown', None)
    assert normalize_time('2026-03-23') == ('2026-03-23', 'day', None)
    assert normalize_time('2026-03-23 12:30')[1] == 'minute'
    assert normalize_time('2026-03-23T12:30+08:00')[1] == 'minute'
    assert normalize_time('2026-13-99 12:30')[0] is None
    assert normalize_time(None, epoch_ms=True)[0] is None
    assert normalize_time(0, epoch_ms=True)[0].startswith('1970-01-01')


def test_time_sort_compares_offsets_without_mutating_raw_precision(tmp_path):
    store = ContentStore(tmp_path / 'time.sqlite3')
    store.ingest(sample(source_item_id='later', title='later', published_at='2026-12-01T01:00:00+00:00'))
    store.ingest(sample(source_item_id='earlier', title='earlier', published_at='2026-12-01T08:30:00+08:00'))
    rows, _ = store.query()
    assert [x['title'] for x in rows] == ['later', 'earlier']
    assert rows[1]['published_at'] == '2026-12-01T08:30:00+08:00'


def test_source_cleaner_protects_money_risk_and_internal_year():
    raw = '<p>金额<span>100</span>万元，不超过10%；风险尚需核实。</p><p>免责声明：不构成投资建议，仅供参考，盈亏自负。</p><p>（文章来源：测试站）</p><script>wrong()</script>'
    text, actions = clean_content(raw, 'html')
    assert '100万元' in text and '不超过10%' in text
    assert '风险尚需核实' in text and '不构成投资建议' in text and '盈亏自负' in text
    assert '<p>' not in text and 'wrong()' not in text and '文章来源' not in text
    pdf, _ = clean_content('1\n证券代码：600519\n2026\n金额100万元\n2\n注意风险。', 'pdf')
    assert not pdf.startswith('1\n') and '\n2026\n' in pdf and '\n2\n' in pdf


def test_quality_gate_does_not_require_replacement_char():
    assert quality_status('abc\x01\x02\x03xyz') == 'low_quality'
    assert quality_status('') == 'empty_text'
    assert quality_status('Actual English text is allowed.') == 'extracted'


def test_double_dedup_and_new_facts_same_source_id_retained(tmp_path):
    store = ContentStore(tmp_path / 'course.sqlite3')
    a = sample()
    assert store.ingest(a)[0]
    assert not store.ingest(a)[0]
    assert not store.ingest(replace(a, source='another_fixture', source_item_id='2'))[0]
    b = replace(a, raw_content='回购20万股，金额200万元。不构成投资建议。', clean_content='回购20万股，金额200万元。不构成投资建议。')
    assert store.ingest(b)[0]
    rows, total = store.query('SH600519')
    assert total == 2 and all(x['raw_content'] and x['clean_content'] for x in rows)
    assert sum(len(x['provenance']) for x in rows) == 3
    assert store.get('fixture', 'fixture-1')['clean_content'] == b.clean_content
    assert store.query("' OR 1=1 --")[1] == 0
    assert store.query('%')[1] == 0
    assert ContentStore(store.path).query('600519.SH')[1] == 2


def test_sqlite_unique_constraints_and_legacy_preservation(tmp_path):
    path = tmp_path / 'course.sqlite3'
    from backend.app.intel.store import AnnouncementStore
    from backend.app.intel.models import Announcement
    old = AnnouncementStore(path)
    legacy = Announcement('old', '600519', '测试公司', 'fixture', '标题', '其他公告', 'raw', 'clean',
                          'https://example.invalid/old', '', '2026-12-07', 'extracted')
    old.insert(legacy)
    store = ContentStore(path)
    assert store.query('600519')[1] == 1
    with store.connect() as conn:
        assert conn.execute('SELECT raw_text FROM announcements').fetchone()[0] == 'raw'
        assert conn.execute('SELECT raw_content FROM intel_documents').fetchone()[0] == 'raw'
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("INSERT INTO intel_source_items VALUES ('fixture','old',1,'')")
        assert any(row['unique'] for row in conn.execute('PRAGMA index_list(intel_documents)'))


def test_labels_have_evidence_and_do_not_turn_shares_into_market():
    labels = classify('关于回购A股股份', '猪价影响尚需核实', '600519')
    assert {(x['scope'], x['target']) for x in labels} == {('stock', '600519'), ('industry', 'agriculture_livestock')}
    assert all(x['evidence'] for x in labels)
    assert all(x['status'] != 'proven_impact' for x in labels)


def test_refresh_detects_new_body_same_id_without_losing_old_version(tmp_path):
    from backend.app.intel.models import Security
    from backend.app.intel.service import IntelService
    class FixtureAdapter:
        source = 'fixture'
        body = b'first'
        downloads = 0
        def resolve_security(self, query):
            return Security('600519', '测试公司', 'fixtureorg', 'sse')
        def list_announcements(self, security, limit=10):
            return [{'announcementId': 'same-id', 'announcementTitle': '回购进展',
                     'adjunctUrl': 'finalpage/fixture.pdf', 'announcementTime': 1000}]
        def download_pdf(self, relative):
            self.downloads += 1
            return self.body
        def article_url(self, relative):
            return 'https://example.invalid/' + relative
    adapter = FixtureAdapter()
    service = IntelService(ContentStore(tmp_path/'refresh.sqlite3'), adapter)
    service.extract_pdf_text = lambda data: ('回购10万股' if data == b'first' else '回购20万股', 'extracted')
    assert service.fetch('600519')['new'] == 1
    assert service.fetch('600519')['new'] == 0 and adapter.downloads == 1
    adapter.body = b'changed'
    assert service.fetch('600519', refresh=True)['new'] == 1
    assert service.store.query('600519')[1] == 2
    assert service.fetch('600519', refresh=True)['new'] == 0


@pytest.mark.parametrize('url', ['http://www.tgb.cn/a/123', 'https://127.0.0.1/a/123',
    'https://youzhiyouxing.cn/api/private', 'https://xueqiu.com/u/1',
    'https://youzhiyouxing.cn/n/materials/2153?redirect=local'])
def test_page_collection_host_path_policy(url):
    with pytest.raises(ValueError):
        JuFlowPageAdapter(url)


def test_juflow_core_real_contract_with_fixture_html_preserves_raw_and_missing_time(monkeypatch):
    adapter = JuFlowPageAdapter('https://youzhiyouxing.cn/n/materials/2153')
    async def fixture_response(url, headers):
        adapter.last_html = '<div class="content-container"><div>3月23日</div><h2>测试标题</h2><div id="zx-material-marker-root"><p>金额100万元。</p><p>不构成投资建议。</p></div></div>'
        return adapter.last_html
    monkeypatch.setattr(adapter, 'get_page_html', fixture_response)
    item = asyncio.run(adapter.fetch_content())
    assert '<p>' in item.raw_content and '<p>' not in item.clean_content
    assert '100万元' in item.clean_content and '不构成投资建议' in item.clean_content
    assert item.published_at is None and item.time_precision == 'unknown'
    assert item.url.endswith('/2153') and item.stock_code == ''


def test_collection_and_query_api_filters_and_cors(tmp_path, monkeypatch):
    store = ContentStore(tmp_path / 'api.sqlite3')
    item = sample(labels=classify('标题', '猪价', '600519'))
    store.ingest(item)
    monkeypatch.setattr(intel_api.service, 'store', store)
    client = TestClient(app)
    data = client.get('/api/intel?query=SH600519&source=all&sort=time').json()
    assert data['total'] == 1 and data['items'][0]['raw_content'] and data['items'][0]['clean_content']
    assert client.get('/api/intel?scope=stock&target=600519.SH').json()['total'] == 1
    assert client.get('/api/intel?scope=industry&target=agriculture_livestock').json()['total'] == 1
    assert client.get('/api/intel?target=600519').status_code == 422
    assert client.post('/api/intel/fetch', json={'source': 'juflow', 'url': 'https://127.0.0.1'}).status_code == 422
    response = client.options('/api/intel/fetch', headers={'Origin': 'http://localhost:5173', 'Access-Control-Request-Method': 'POST', 'Access-Control-Request-Headers': 'content-type'})
    assert response.status_code == 200 and 'POST' in response.headers['access-control-allow-methods']
