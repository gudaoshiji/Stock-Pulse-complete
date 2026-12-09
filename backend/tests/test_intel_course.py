"""Deterministic fixtures test behavior, not external source availability."""
import asyncio
import json
import sqlite3
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from backend.app.intel.adapter import CNINFOAdapter
from backend.app.intel.content_store import ContentStore
from backend.app.intel.juflow_adapter import JuFlowPageAdapter
from backend.app.intel.models import IntelContent
from backend.app.intel.processing import (classify, clean_content, identify_security, normalize_code, normalize_time, parse_security_query, quality_status)
from backend.app.main import app
from backend.app.intel import api as intel_api


def sample(**changes):
    value = IntelContent(source_item_id='fixture-1', stock_code='600519', company_name='测试公司',
        source='fixture', title='回购进展', raw_content='回购 10 万股，金额 100 万元。不构成投资建议。',
        clean_content='回购 10 万股，金额 100 万元。不构成投资建议。', url='https://example.invalid/1',
        published_at='2026-12-01', fetched_at='2026-12-07T00:00:00+00:00', parse_status='extracted')
    return replace(value, **changes)


def test_source_backed_security_search_returns_market_candidates(monkeypatch):
    candidates=[
        {'stock_code':'600519','company_name':'贵州茅台','market':'CN_A','exchange':'SSE','security_id':'CN_A:SSE:600519'},
        {'stock_code':'000858','company_name':'五粮液','market':'CN_A','exchange':'SZSE','security_id':'CN_A:SZSE:000858'},
    ]
    monkeypatch.setattr(CNINFOAdapter,'search_securities',lambda self,query,market='':candidates)
    response=TestClient(app).post('/api/intel/securities/search',json={'query':'贵州'})
    assert response.status_code==200
    payload=response.json()
    assert payload['source']=='巨潮资讯网'
    assert [row['stock_code'] for row in payload['items']]==['600519','000858']
    assert payload['items'][0]['security_id']=='CN_A:SSE:600519'


def test_source_backed_security_search_rejects_empty_query():
    response=TestClient(app).post('/api/intel/securities/search',json={'query':''})
    assert response.status_code==422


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
            conn.execute("INSERT INTO intel_source_items(source,source_item_id,security_id,document_id,metadata_hash) VALUES ('fixture','old','CN_A:SSE:600519',1,'')")


def test_market_identity_prevents_cross_exchange_dedupe_and_keeps_code_aliases(tmp_path):
    store=ContentStore(tmp_path/'markets.sqlite3')
    common=dict(source_item_id='same-source-id',stock_code='00700',company_name='同码测试',source='CNINFO',
                title='同标题',raw_content='正文',clean_content='正文',url='https://example.invalid/a.pdf',
                published_at='2026-12-01',fetched_at='2026-12-08',parse_status='extracted')
    hk=IntelContent(**common,market='HK',exchange='HKEX',security_id='HK:HKEX:00700',security_aliases=['00700.HK'],security_alias_exchanges={'00700':'HKEX','00700.HK':'HKEX'},labels=[{'scope':'stock','target':'HK:HKEX:00700'}])
    mainland=IntelContent(**common,market='CN_A',exchange='SSE',security_id='CN_A:SSE:00700',security_aliases=['SH00700'],labels=[{'scope':'stock','target':'CN_A:SSE:00700'}])
    assert store.ingest(hk)[0]
    assert store.ingest(mainland)[0]
    assert store.query('00700')[1]==2
    assert store.query('00700.HK')[1]==1
    assert store.query('00700.HK',market='HK')[1]==1
    assert store.query('00700',market='HK')[1]==1
    assert store.query('00700',market='CN_A')[1]==1
    assert store.query(scope='stock',security_id='HK:HKEX:00700')[1]==1
    assert store.query(scope='stock',security_id='CN_A:SSE:00700')[1]==1
    assert store.query(scope='stock',security_id='HK:HKEX:00700')[0][0]['security_id']=='HK:HKEX:00700'
    with store.connect() as conn:
        assert conn.execute('SELECT count(*) FROM intel_source_items').fetchone()[0]==2
        assert conn.execute('SELECT count(*) FROM intel_observations').fetchone()[0]==2


def test_market_migration_preserves_old_database_rows_and_makes_backup(tmp_path):
    import hashlib
    path=tmp_path/'legacy-market.sqlite3'
    with sqlite3.connect(path) as conn:
        conn.executescript('''
          CREATE TABLE intel_documents(id INTEGER PRIMARY KEY,content_hash TEXT NOT NULL UNIQUE,stock_code TEXT NOT NULL,
            company_name TEXT NOT NULL,title TEXT NOT NULL,source TEXT NOT NULL,raw_content TEXT NOT NULL,clean_content TEXT NOT NULL,
            url TEXT NOT NULL,published_at TEXT,fetched_at TEXT NOT NULL,parse_status TEXT NOT NULL,payload TEXT NOT NULL);
          CREATE TABLE intel_source_items(source TEXT NOT NULL,source_item_id TEXT NOT NULL,document_id INTEGER NOT NULL,
            metadata_hash TEXT NOT NULL,PRIMARY KEY(source,source_item_id));
          CREATE TABLE intel_observations(source TEXT NOT NULL,source_item_id TEXT NOT NULL,document_id INTEGER NOT NULL,
            raw_hash TEXT NOT NULL,raw_content TEXT NOT NULL,url TEXT NOT NULL,published_raw TEXT NOT NULL,fetched_at TEXT NOT NULL,
            PRIMARY KEY(source,source_item_id,document_id,raw_hash));
          CREATE TABLE intel_labels(document_id INTEGER NOT NULL,scope TEXT NOT NULL,target TEXT NOT NULL,payload TEXT NOT NULL,
            PRIMARY KEY(document_id,scope,target));
        ''')
        payload=json.dumps({'source_item_id':'legacy-1','stock_code':'600519','company_name':'贵州茅台','source':'CNINFO',
            'title':'旧记录','raw_content':'原始文本','clean_content':'清洗文本','url':'https://example.invalid/legacy.pdf',
            'published_at':'2026-12-01','fetched_at':'2026-12-08','parse_status':'extracted','announcement_type':'其他公告',
            'labels':[{'scope':'stock','target':'600519','status':'source_declared','basis':'source_security_metadata','evidence':{'text':'600519'}}]},ensure_ascii=False)
        conn.execute('INSERT INTO intel_documents VALUES(1,?,?,?,?,?,?,?,?,?,?,?,?)',
            ('legacyhash','600519','贵州茅台','旧记录','CNINFO','原始文本','清洗文本','https://example.invalid/legacy.pdf',
             '2026-12-01','2026-12-08','extracted',payload))
        conn.execute("INSERT INTO intel_source_items VALUES('CNINFO','legacy-1',1,'meta')")
        conn.execute("INSERT INTO intel_observations VALUES('CNINFO','legacy-1',1,?,'原始文本','https://example.invalid/legacy.pdf','raw-time','2026-12-08')",
                     (hashlib.sha256('原始文本'.encode()).hexdigest(),))
        conn.execute("INSERT INTO intel_labels VALUES(1,'stock','600519',?)",(json.dumps({'scope':'stock','target':'600519'},ensure_ascii=False),))
    store=ContentStore(path)
    backup=path.with_name(path.name+'.pre-market-migration.bak')
    assert backup.exists()
    with sqlite3.connect(path) as conn:
        assert conn.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
        assert conn.execute('SELECT count(*) FROM intel_documents').fetchone()[0]==1
        assert conn.execute('SELECT raw_content,clean_content FROM intel_documents').fetchone()==('原始文本','清洗文本')
        assert conn.execute('SELECT market,exchange,security_id FROM intel_documents').fetchone()==('CN_A','SSE','CN_A:SSE:600519')
        assert conn.execute('SELECT count(*) FROM intel_source_items').fetchone()[0]==1
        assert conn.execute('SELECT count(*) FROM intel_observations').fetchone()[0]==1
    assert store.query('SH600519')[1]==1
    assert store.query('600519',scope='stock',target='600519.SH')[1]==1
    with sqlite3.connect(backup) as conn:
        assert conn.execute('SELECT count(*) FROM intel_documents').fetchone()[0]==1
        assert conn.execute('SELECT raw_content,clean_content FROM intel_documents').fetchone()==('原始文本','清洗文本')
    first_hash=store.query('600519')[0][0]['content_hash']
    store=ContentStore(path)
    assert store.query('600519')[0][0]['content_hash']==first_hash


def test_market_symbol_parsing_and_cninfo_alias_resolution(monkeypatch):
    import json
    samples={
        '万达轴承':[{'code':'920002','zwjc':'万达轴承','category':'A股','orgId':'gfbj0873843'}],
        '920002':[{'code':'920002','zwjc':'万达轴承','category':'A股','orgId':'gfbj0873843'}],
        '诺思兰德':[{'code':'430047','zwjc':'诺思兰德','category':'A股','orgId':'9900006121'},
                    {'code':'920047','zwjc':'诺思兰德','category':'A股','orgId':'9900006121'}],
        '430047':[{'code':'430047','zwjc':'诺思兰德','category':'A股','orgId':'9900006121'}],
        '920047':[{'code':'920047','zwjc':'诺思兰德','category':'A股','orgId':'9900006121'}],
        '腾讯控股':[{'code':'00700','zwjc':'腾讯控股','category':'港股','orgId':'gshk0000700'}],
        '00700':[{'code':'00700','zwjc':'腾讯控股','category':'港股','orgId':'gshk0000700'}],
    }
    monkeypatch.setattr(CNINFOAdapter,'_request',classmethod(lambda cls,url,form:json.dumps(samples.get(form['keyWord'],[]),ensure_ascii=False).encode()))
    adapter=CNINFOAdapter()
    bse=adapter.resolve_security('BJ920002')
    assert (bse.market,bse.exchange,bse.security_id,bse.column)==('CN_A','BSE','CN_A:BSE:920002','sse')
    neeqa=adapter.resolve_security('430047.NEEQ')
    assert neeqa.stock_code=='920047' and neeqa.exchange=='BSE' and {'430047','920047'}<=set(neeqa.aliases)
    assert neeqa.alias_exchanges['430047']=='NEEQ'
    hk=adapter.resolve_security('00700.HK')
    assert hk.stock_code=='00700' and hk.exchange=='HKEX' and hk.market=='HK' and hk.column=='hke'
    assert parse_security_query('HK00700')==('00700','HKEX')
    assert parse_security_query('700.HK')==('00700','HKEX')
    assert parse_security_query('920002.BJ')==('920002','BSE')
    assert identify_security('002594','A股','gshk0001211')[1]=='SZSE'
    with pytest.raises(ValueError,match='不一致'):
        parse_security_query('BJ920002.HK')


def test_cninfo_a_h_security_search_traditional_names_and_short_hk_codes(monkeypatch):
    import json
    from backend.app.intel.adapter import CNINFOAdapter
    rows=[
        {'code':'601899','zwjc':'紫金矿业','category':'A股','orgId':'9900004143'},
        {'code':'02899','zwjc':'紫金矿业','category':'港股','orgId':'9900004143'},
        {'code':'002899','zwjc':'英派斯','category':'A股','orgId':'9900033211'},
        {'code':'002594','zwjc':'比亚迪','category':'A股','orgId':'gshk0001211'},
        {'code':'01211','zwjc':'比亚迪股份','category':'港股','orgId':'gshk0001211'},
        {'code':'00285','zwjc':'比亚迪电子','category':'港股','orgId':'gshk0000285'},
    ]
    adapter=CNINFOAdapter();searched=[]
    adapter._request=lambda url,form:(searched.append(form['keyWord']) or json.dumps(rows,ensure_ascii=False).encode())

    zijin=adapter.search_securities('紫金礦業')
    assert searched[-1]=='紫金矿业'
    assert {(x['stock_code'],x['market']) for x in zijin}=={('601899','CN_A'),('02899','HK')}
    assert {x['security_id'] for x in zijin}=={'CN_A:SSE:601899','HK:HKEX:02899'}
    assert adapter.resolve_security('紫金礦業','HK').security_id=='HK:HKEX:02899'
    assert adapter.search_securities('02899')[0]['security_id']=='HK:HKEX:02899'
    assert adapter.search_securities('02899.HK')[0]['security_id']=='HK:HKEX:02899'

    short=adapter.search_securities('2899')
    assert {(x['stock_code'],x['market']) for x in short}=={('002899','CN_A'),('02899','HK')}
    with pytest.raises(ValueError,match='多个匹配证券'):
        adapter.resolve_security('2899')

    byd=adapter.search_securities('比亞迪')
    assert {(x['stock_code'],x['market']) for x in byd}=={('002594','CN_A'),('01211','HK')}
    assert adapter.resolve_security('01211.HK','HK').security_id=='HK:HKEX:01211'


def test_historical_neeq_code_alias_queries_current_bse_identity(tmp_path):
    store=ContentStore(tmp_path/'historical-alias.sqlite3')
    item=sample(source_item_id='bse-current',stock_code='920047',company_name='诺思兰德',
        market='CN_A',exchange='BSE',security_id='CN_A:BSE:920047',
        security_aliases=['430047','NEEQ430047','920047'],security_alias_exchanges={'430047':'NEEQ','NEEQ430047':'NEEQ','920047':'BSE'})
    assert store.ingest(item)[0]
    assert store.query('NEEQ430047')[1]==1
    assert store.query('430047.NEEQ')[1]==1
    assert store.query('430047',market='CN_NEEQ')[1]==0
    assert store.query('920047',market='CN_A')[1]==1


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
        def list_announcements(self, security, limit=10, page=1, days=180):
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


def test_automatic_source_check_is_persistent_and_manual_refresh_bypasses_ttl(tmp_path):
    from backend.app.intel.models import Security
    from backend.app.intel.service import IntelService
    class CountingAdapter:
        source='fixture'
        calls=0
        def resolve_security(self, query):
            return Security('600519','测试公司','fixtureorg','sse',security_id='CN_A:SSE:600519')
        def list_announcements(self, security, limit=10, page=1, days=180):
            from backend.app.intel.adapter import AnnouncementPage
            self.calls+=1
            return AnnouncementPage([],source_total=0)
        def download_pdf(self, relative): raise AssertionError('empty metadata must not download')
        def article_url(self, relative): return relative
    path=tmp_path/'check-cache.sqlite3';adapter=CountingAdapter();store=ContentStore(path)
    service=IntelService(store,adapter)
    first=service.fetch('600519',automatic=True)
    assert first['cache_hit'] is False and first['days']==180 and adapter.calls==1
    reopened=IntelService(ContentStore(path),adapter)
    second=reopened.fetch('600519',automatic=True)
    assert second['cache_hit'] is True and second['checked_recently'] is True and adapter.calls==1
    third=reopened.fetch('600519',automatic=False)
    assert third['cache_hit'] is False and adapter.calls==2


def test_unicode_quality_report_preserves_normal_zh_traditional_and_english():
    from backend.app.intel.processing import quality_report
    samples=[
        '中国工商银行股份有限公司关于发行债券的公告。金额人民币200亿元，风险提示：尚需监管批准。',
        '中國工商銀行股份有限公司證券變動月報表；截至2026年11月，已發行股份數目為9,090,558,139股。',
        'Industrial and Commercial Bank of China Limited announced a dividend of RMB 0.1511 per share.',
    ]
    assert [quality_report(text)['status'] for text in samples]==['extracted']*3


def test_mixed_unicode_damage_is_rejected_and_body_only_labels_are_not_created():
    from backend.app.intel.processing import quality_report, classify
    damaged='中国工商银行股份有限公司' + ' שלום࠰ಥʹ̈́ʿഐၑהϞࠢʮ̡' * 12 + 'INDUSTRIAL AND COMMERCIAL BANK'
    report=quality_report(damaged)
    assert report['status']=='low_quality'
    assert 'mixed_unrelated_scripts' in report['reasons']
    assert report['metrics']['unusual_script_groups']>=4
    assert not any(label['target']=='artificial_intelligence'
                   for label in classify('海外监管公告','','01398',security_id='HK:HKEX:01398',market='HK',exchange='HKEX')
                   if label['basis']=='dictionary_mention')


def test_quality_schema_migration_keeps_raw_and_removes_corrupt_body_labels(tmp_path):
    import sqlite3
    from backend.app.intel.models import IntelContent
    from backend.app.intel.processing import classify
    path=tmp_path/'quality-migration.sqlite3';store=ContentStore(path)
    raw='工业和商业银行（工商银行）'+' שלום࠰ಥʹ̈́ʿഐၑה人工智能' * 12+'INDUSTRIAL AND COMMERCIAL BANK'
    item=IntelContent(source_item_id='icbc-quality',stock_code='01398',company_name='工商银行',
        source='巨潮资讯网',title='海外监管公告',raw_content=raw,clean_content=raw,
        url='https://example.invalid/icbc.pdf',published_at='2026-12-09T00:00:00+00:00',
        fetched_at='2026-12-09T00:01:00+00:00',parse_status='extracted',market='HK',exchange='HKEX',
        security_id='HK:HKEX:01398',labels=classify('海外监管公告',raw,'01398','工商银行',security_id='HK:HKEX:01398',market='HK',exchange='HKEX'))
    inserted,doc_id=store.ingest(item);assert inserted
    with sqlite3.connect(path) as conn:conn.execute('UPDATE intel_schema_version SET version=2')
    migrated=ContentStore(path)
    rows,total=migrated.query(scope='stock',security_id='HK:HKEX:01398')
    row=next(value for value in rows if value['id']==doc_id)
    assert total==1 and row['parse_status']=='low_quality'
    assert row['raw_content']=='' and row['raw_content_available'] is True and row['clean_content']==''
    with migrated.connect() as conn:
        stored=conn.execute('select raw_content from intel_documents where id=?',(doc_id,)).fetchone()[0]
    assert stored==raw
    assert all(label['target']!='artificial_intelligence' for label in row['labels'])
    assert migrated.query(query='人工智能',scope='stock',security_id='HK:HKEX:01398')[1]==0
    assert row['quality_report']['status']=='low_quality'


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
    ranked=client.get('/api/intel?scope=stock&security_id=CN_A:SSE:600519&keywords=回购&sort=relevance').json()
    assert ranked['total']==1
    assert ranked['items'][0]['relevance_score']>0
    assert ranked['items'][0]['relevance_breakdown']['security_match']['matched'] is True
    assert ranked['items'][0]['relevance_breakdown']['popularity']['status']=='not_available'
    assert client.get('/api/intel?scope=stock&security_id=HK:HKEX:00700').status_code==200
    assert client.get('/api/intel?security_id=CN_A:SSE:600519').status_code==422
    assert client.get('/api/intel?sort=hot').status_code==422
    assert client.get('/api/intel?target=600519').status_code == 422
    assert client.post('/api/intel/fetch', json={'source': 'juflow', 'url': 'https://127.0.0.1'}).status_code == 422
    response = client.options('/api/intel/fetch', headers={'Origin': 'http://localhost:5173', 'Access-Control-Request-Method': 'POST', 'Access-Control-Request-Headers': 'content-type'})
    assert response.status_code == 200 and 'POST' in response.headers['access-control-allow-methods']


def test_relevance_score_is_explainable_and_freshness_uses_published_time():
    from datetime import datetime, timezone
    now=datetime(2026,12,9,12,tzinfo=timezone.utc)
    fresh={'security_id':'CN_A:SSE:600519','title':'贵州茅台回购进展','clean_content':'贵州茅台回购金额100万元','published_at':'2026-12-09T00:00:00+00:00','time_precision':'second'}
    older={'security_id':'CN_A:SSE:600519','title':'其他公告','clean_content':'正文','published_at':'2026-12-01T00:00:00+00:00','time_precision':'second'}
    fresh=ContentStore._score_relevance(fresh,['贵州茅台','回购'],'CN_A:SSE:600519',now)
    older=ContentStore._score_relevance(older,['贵州茅台','回购'],'CN_A:SSE:600519',now)
    assert fresh['relevance_score']>older['relevance_score']
    assert fresh['relevance_breakdown']['security_match']['points']==5
    assert fresh['relevance_breakdown']['title_keywords']['matched_terms']==['贵州茅台','回购']
    assert fresh['relevance_breakdown']['body_keywords']['matched_terms']==['贵州茅台','回购']
    assert fresh['freshness_score']==1.5
    assert older['freshness_score']==0
    assert fresh['relevance_breakdown']['popularity']['points']==0
