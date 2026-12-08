"""Small live CNINFO validation for market identity, storage and UI. No data is committed."""
import json
import os
import socket
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'.run'/'market-expansion'/'20261208'/f'live-e2e-{datetime.now().strftime("%H%M%S")}'
OUT.mkdir(parents=True,exist_ok=True)
reuse_db=os.getenv('MARKET_E2E_DB')
DB=Path(reuse_db).resolve() if reuse_db else OUT/'market-expansion.sqlite3'
if DB.exists() and not reuse_db: raise RuntimeError(f'Refusing to overwrite test database: {DB}')
opener=build_opener(ProxyHandler({}))
with socket.socket() as sock:
    sock.bind(('127.0.0.1',0));PORT=sock.getsockname()[1]
BASE=f'http://127.0.0.1:{PORT}'
env=os.environ.copy();env['A_SHARE_INTEL_DB']=str(DB)
log=(OUT/'server.log').open('w',encoding='utf-8')
server=subprocess.Popen([sys.executable,'-m','uvicorn','backend.app.main:app','--host','127.0.0.1','--port',str(PORT)],cwd=ROOT,env=env,stdout=log,stderr=log)
result={'passed':False,'mode':'cached-live-replay' if reuse_db else 'fresh-live',
        'base':BASE,'database':str(DB),'markets':[],'browser':{},'neeq_standalone':{}}

def call(path,body=None,timeout=300):
    request=Request(BASE+path,data=json.dumps(body).encode() if body is not None else None,
                    headers={'Content-Type':'application/json','Accept':'application/json'})
    try:
        with opener.open(request,timeout=timeout) as response:return response.status,json.loads(response.read())
    except HTTPError as exc:
        try:detail=json.loads(exc.read()).get('detail','')
        except Exception:detail=''
        return exc.code,{'detail':detail}

try:
    for _ in range(120):
        try:
            status,health=call('/api/v1/health',timeout=2)
            if status==200:break
        except OSError:time.sleep(.25)
    else:raise RuntimeError('Isolated server did not become healthy')
    targets=[
        {'input':'SH600519','name':'贵州茅台','market':'CN_A','exchange':'SSE','code':'600519'},
        {'input':'SZ002594','name':'比亚迪','market':'CN_A','exchange':'SZSE','code':'002594'},
        {'input':'BJ920002','name':'万达轴承','market':'CN_A','exchange':'BSE','code':'920002'},
        {'input':'430047.NEEQ','name':'诺思兰德','market':'CN_A','exchange':'BSE','code':'920047','historical_alias':'430047'},
        {'input':'00700.HK','name':'腾讯控股','market':'HK','exchange':'HKEX','code':'00700'},
    ]
    for target in targets:
        status,first=call('/api/intel/fetch',{'query':target['input'],'limit':2,'source':'cninfo'})
        if status!=200:raise RuntimeError({'case':target['input'],'first_http':status,'detail':first.get('detail')})
        assert first['stock_code']==target['code'] and first['company_name']==target['name'],(target,first)
        assert first['market']==target['market'] and first['exchange']==target['exchange'],(target,first)
        assert first['security_id']==f"{target['market']}:{target['exchange']}:{target['code']}"
        assert first['total']==2 and first['new']+first['duplicate']==2
        if target.get('historical_alias'):
            assert target['historical_alias'] in first['security_aliases']
        name_status,second=call('/api/intel/fetch',{'query':target['name'],'limit':2,'source':'cninfo'})
        assert name_status==200,(target,name_status,second)
        assert second['stock_code']==target['code'] and second['security_id']==first['security_id']
        assert second['new']==0 and second['duplicate']==2,(target,second)
        listing_status,listing=call('/api/intel?'+__import__('urllib.parse',fromlist=['urlencode']).urlencode(
            {'query':target.get('historical_alias',target['code']),'market':target['market'],'limit':10}))
        assert listing_status==200 and listing['total']>=2,(target,listing_status,listing)
        assert all(row['security_id']==first['security_id'] and row['market']==target['market'] and row['exchange']==target['exchange'] for row in listing['items'])
        assert all(any(label['scope']=='stock' and label['target']==first['security_id'] for label in row['labels']) for row in listing['items'])
        target['first']={k:first[k] for k in ['total','new','duplicate','failed','market','exchange','stock_code','security_id']}
        target['repeat']={k:second[k] for k in ['total','new','duplicate','failed']}
        target['parse_statuses']=[row['parse_status'] for row in listing['items']]
        target['stored_for_security']=listing['total']
        target['raw_clean_chars']=[{'raw':len(row['raw_content']),'clean':len(row['clean_content'])} for row in listing['items']]
        target['browser_query']=target.get('historical_alias',target['code'])
        result['markets'].append(target)
    status,neeq=call('/api/intel?market=CN_NEEQ&limit=100')
    assert status==200
    result['neeq_standalone']={'stored_rows':neeq['total'],'note':'430047 is resolved through CNINFO to active BSE secCode 920047; it is retained as a NEEQ historical alias, not mislabeled as a current NEEQ security.'}
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        page=browser.new_page(viewport={'width':1440,'height':1050})
        errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
        page.goto(BASE,wait_until='networkidle');expect(page.locator('#stock-meta')).to_contain_text('AAPL')
        page.locator('nav a[href="#intel"]').click()
        page.locator('#intel-market').select_option('HK')
        page.locator('#intel-query').fill('00700.HK')
        with page.expect_response(lambda response:'/api/intel/fetch' in response.url and response.request.method=='POST',timeout=240000) as live_fetch:
            page.locator('#intel-fetch').click()
        live_result=live_fetch.value.json()
        expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false',timeout=30000)
        assert live_result['market']=='HK' and live_result['exchange']=='HKEX'
        assert live_result['total']>=2 and live_result['new']+live_result['duplicate']==live_result['total']
        expect(page.locator('#intel-status')).to_contain_text('实时获取完成')
        expect(page.locator('#intel-new')).to_have_text(str(live_result['new']))
        expect(page.locator('#intel-duplicate')).to_have_text(str(live_result['duplicate']))
        assert page.locator('.intel-item').count()>=2
        page.locator('#intel').screenshot(path=OUT/'hkex-live-fetch.png',animations='disabled',style='.top{visibility:hidden!important}')
        page.locator('#intel-market').select_option('CN_NEEQ')
        page.locator('#intel-query').fill('430047')
        page.locator('#intel-search').click()
        expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false')
        expect(page.locator('.intel-item')).to_have_count(0)
        expect(page.locator('#intel-feed')).to_contain_text('暂无匹配的已采集信息')
        expect(page.locator('#intel-fetch')).to_be_enabled()
        neeq_shot=OUT/'neeq-current-market-no-source-records.png'
        page.locator('#intel').screenshot(path=neeq_shot,animations='disabled',style='.top{visibility:hidden!important}')
        result['neeq_standalone']['browser_empty_state_screenshot']=str(neeq_shot)
        market_views=[('SSE','CN_A','SH600519','贵州茅台','上交所'),('SZSE','CN_A','SZ002594','比亚迪','深交所'),
                      ('BSE','CN_A','BJ920002','万达轴承','北交所'),('NEEQ alias','CN_A','NEEQ430047','诺思兰德','北交所'),
                      ('HKEX','HK','00700.HK','腾讯控股','港交所')]
        shots=[]
        for name,market,query,company,exchange_label in market_views:
            page.locator('#intel-market').select_option(market)
            expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false')
            page.locator('#intel-query').fill(query);page.locator('#intel-search').click()
            expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false')
            expect(page.locator('.intel-item').first).to_be_visible()
            assert page.locator('.intel-item').count()>=2
            expect(page.locator('#intel-feed')).to_contain_text(exchange_label)
            page.locator('.intel-item').first.click()
            expect(page.locator('#intel-detail')).to_contain_text(company)
            expect(page.locator('#intel-detail')).to_contain_text('统一证券标识')
            path=OUT/f'{name.lower().replace(" ","-")}.png'
            page.locator('#intel').screenshot(path=path,animations='disabled',style='.top{visibility:hidden!important}')
            shots.append(str(path))
        result['browser']={'checks':['market_filter','qualified_search','market_badges','security_id_and_alias_detail','all_records_visible','live_ui_fetch_includes_selected_market','neeq_empty_state_with_live_fetch_entry'],
                           'neeq_filter_empty_state_screenshot':str(neeq_shot),
                           'live_fetch_result':{k:live_result[k] for k in ['total','new','duplicate','failed','market','exchange','stock_code','security_id']},
                           'screenshots':shots,'page_errors':errors}
        assert not errors
        browser.close()
    import sqlite3
    with sqlite3.connect(DB) as conn:
        result['database']={'documents':conn.execute('SELECT count(*) FROM intel_documents').fetchone()[0],
            'markets':conn.execute('SELECT market,exchange,count(*) FROM intel_documents GROUP BY market,exchange ORDER BY market,exchange').fetchall(),
            'source_items':conn.execute('SELECT count(*) FROM intel_source_items').fetchone()[0],
            'observations':conn.execute('SELECT count(*) FROM intel_observations').fetchone()[0],
            'unique_security_hashes':conn.execute('SELECT count(*)=count(DISTINCT content_hash) FROM intel_documents').fetchone()[0],
            'integrity':conn.execute('PRAGMA integrity_check').fetchone()[0]}
    result['passed']=True
finally:
    server.terminate();server.wait(timeout=15);log.close()
    (OUT/'results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False,indent=2))
