"""Local CP3 browser acceptance. Real sources; no fabricated article responses.

Starts the unchanged audited backend worker in an isolated private database.
Seeds one real archived HTML article and the known real bad PDF extraction for
safety/quality display tests. Live 600519/000858 collection is done by UI clicks.
Screenshots and source content stay in .run/ (Git ignored), never committed.
"""
import hashlib
import json
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timezone
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.app.intel.content_store import ContentStore
from backend.app.intel.models import IntelContent
from backend.app.intel.processing import quality_status, classify
from playwright.sync_api import sync_playwright, expect


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def seed_real_archive(folder):
    store = ContentStore(folder/'acceptance.sqlite3')
    source_db = ROOT/'research/course_acceptance/private/20261207T142911843999Z/acceptance.sqlite3'
    with sqlite3.connect(source_db.as_uri()+'?mode=ro', uri=True) as conn:
        payload = conn.execute("SELECT payload FROM intel_documents WHERE source='有知有行'").fetchone()[0]
    store.ingest(IntelContent(**json.loads(payload)))
    bad_db = ROOT/'research/a_share_intel/samples/live_validation_final.sqlite3'
    with sqlite3.connect(bad_db.as_uri()+'?mode=ro', uri=True) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT * FROM announcements WHERE announcement_id='1225704517'").fetchone()
    assert quality_status(row['raw_text']) == 'low_quality'
    store.ingest(IntelContent(source_item_id=row['announcement_id'], stock_code=row['stock_code'],
        company_name=row['company_name'], source=row['source'], title=row['title'],
        raw_content=row['raw_text'], clean_content='', url=row['source_url'], published_at=row['published_at'],
        fetched_at=row['fetched_at'], parse_status='low_quality', time_precision='millisecond',
        labels=classify(row['title'], '', row['stock_code'])))
    return {'kind':'real_archived_samples_not_live_collection','records':2,
            'html_source':str(source_db.relative_to(ROOT)),'bad_pdf_source':str(bad_db.relative_to(ROOT))}


def run():
    folder = ROOT/'.run/cp3'/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    folder.mkdir(parents=True)
    protected = [ROOT/'research/a_share_intel/samples/live_validation_final.sqlite3',
                 ROOT/'research/juflow/private/dataset.jsonl',
                 ROOT/'research/course_acceptance/private/20261207T142911843999Z/acceptance.sqlite3']
    hashes = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in protected}
    result={'folder':str(folder.relative_to(ROOT)),'seed':seed_real_archive(folder),'checks':[], 'passed':False}
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0)); port=sock.getsockname()[1]
    base=f'http://127.0.0.1:{port}'
    log=(folder/'server.log').open('w',encoding='utf-8')
    server=subprocess.Popen([sys.executable,'scripts/accept_intel_backend.py','--worker',str(port),str(folder)],cwd=ROOT,stdout=log,stderr=log)
    try:
        for _ in range(100):
            try:
                with urlopen(base+'/api/v1/health',timeout=1):break
            except OSError:time.sleep(.2)
        else:raise RuntimeError('Local backend did not start')
        with sync_playwright() as p:
            options={'headless':True}
            if os.getenv('CHROMIUM_PATH'):options['executable_path']=os.environ['CHROMIUM_PATH']
            browser=p.chromium.launch(**options)
            page=browser.new_page(viewport={'width':1440,'height':1100},device_scale_factor=1)
            page.set_default_timeout(15000)
            errors=[]; consoles=[]; calls=[]; failed=[]
            page.on('pageerror',lambda e:errors.append(str(e)))
            page.on('console',lambda msg:consoles.append({'type':msg.type,'text':msg.text}))
            page.on('requestfailed',lambda req:failed.append({'url':req.url,'failure':req.failure}))
            def capture(response):
                if '/api/intel' in response.url:
                    item={'url':response.url,'status':response.status,'method':response.request.method}
                    try:item['response']=response.json()
                    except Exception:pass
                    calls.append(item)
            page.on('response',capture)
            def check(name):
                result['checks'].append(name);print('PASS',name,flush=True)
                write(folder/'browser_results.json',result)
            def query(value):
                page.locator('#intel-query').fill(value)
                page.locator('#intel-search').click()
                expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false',timeout=30000)
                expect(page.locator('#intel-status')).to_contain_text('本地已采集信息总览' if not value else '本地搜索完成')
            assert page.locator('#intel-search').text_content()=='搜索'
            assert page.locator('#intel-fetch').text_content()=='实时获取'
            assert page.locator('#intel-refresh').count()==0
            page.goto(base)
            expect(page.locator('#stock-meta')).to_contain_text('AAPL')
            page.locator('nav a[href="#intel"]').click()
            expect(page.locator('#intel-title')).to_be_visible()
            check('independent_area_and_original_market_loaded')
            page.locator('#intel-query').fill('600519')
            with page.expect_response(lambda r:'/api/intel/fetch' in r.url and r.request.method=='POST',timeout=240000) as response:
                page.locator('#intel-fetch').click()
                expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','true')
                expect(page.locator('#intel-fetch')).to_be_disabled()
            first=response.value.json()
            expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false',timeout=30000)
            assert first['total']==10 and first['new']==10 and first['failed']==0,first
            expect(page.locator('#intel-total')).to_have_text('10')
            expect(page.locator('#intel-new')).to_have_text('10')
            expect(page.locator('.intel-item')).to_have_count(10)
            expect(page.locator('#intel-raw')).not_to_be_empty()
            expect(page.locator('#intel-clean')).not_to_be_empty()
            assert page.locator('.intel-original-link').get_attribute('href').startswith('https://static.cninfo.com.cn/finalpage/')
            page.locator('#intel').screenshot(path=folder/'first-fetch-desktop.png')
            check('live_600519_10_items_first_new_10_raw_clean_pdf_link')
            with page.expect_response(lambda r:'/api/intel/fetch' in r.url and r.request.method=='POST',timeout=240000) as response:
                page.locator('#intel-fetch').click()
            second=response.value.json()
            expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false',timeout=30000)
            assert second['new']==0 and second['duplicate']==10 and second['failed']==0
            assert {x['announcement_id'] for x in first['items']}=={x['announcement_id'] for x in second['items']}
            expect(page.locator('#intel-new')).to_have_text('0')
            expect(page.locator('#intel-duplicate')).to_have_text('10')
            raw=page.locator('#intel-raw').text_content();clean=page.locator('#intel-clean').text_content()
            assert raw and clean and raw!=clean
            page.locator('[data-intel-view="raw"]').click();expect(page.locator('#intel-clean')).not_to_be_visible()
            page.locator('[data-intel-view="clean"]').click();expect(page.locator('#intel-raw')).not_to_be_visible()
            page.locator('[data-intel-view="compare"]').click();expect(page.locator('#intel-raw')).to_be_visible()
            page.locator('#intel').screenshot(path=folder/'repeat-compare-desktop.png')
            check('same_live_batch_second_new_0_duplicate_10_and_text_modes')
            query('贵州茅台');expect(page.locator('.intel-item')).to_have_count(10)
            query('利润分配');assert page.locator('.intel-item').count()>=1
            page.locator('#intel-scope').select_option('stock');expect(page.locator('#intel-status')).to_contain_text('本地搜索完成')
            expect(page.locator('.intel-item .intel-tag').first).to_contain_text('个股候选')
            page.locator('#intel-sort').select_option('time_asc');expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false')
            # Check real backend ordering rather than guessing formatted locale strings.
            last=next(x for x in reversed(calls) if x['method']=='GET' and 'sort=time_asc' in x['url'])
            values=[x['published_at'] for x in last['response']['items'] if x['published_at']]
            assert values==sorted(values)
            page.locator('#intel-scope').select_option('');expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false')
            check('company_keyword_scope_and_time_filters')
            # No extra collection: source HTML is a real archived backend record seeded above.
            query('Constitution')
            expect(page.locator('.intel-item')).to_have_count(1)
            expect(page.locator('#intel-raw')).to_contain_text('<')
            assert page.locator('#intel-raw *').count()==0
            assert '<p' not in page.locator('#intel-clean').text_content()
            expect(page.locator('.intel-detail-meta')).to_contain_text('仅日期')
            page.locator('#intel-source').select_option('juflow');expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false')
            page.locator('#intel').screenshot(path=folder/'real-html-safe-text.png')
            check('real_archived_html_text_nodes_only_and_day_precision_source_filter')
            page.locator('#intel-source').select_option('all');expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false')
            query('300750')
            expect(page.locator('.intel-warning')).to_contain_text('质量较低')
            expect(page.locator('#intel-clean')).to_contain_text('正文不可用')
            page.locator('#intel').screenshot(path=folder/'real-low-quality.png')
            check('real_archived_bad_pdf_explicit_state_no_invented_clean_text')
            query('不存在的研究关键词abcdef')
            expect(page.locator('#intel-feed')).to_contain_text('暂无匹配')
            # Deliberate network failure, not fabricated financial content.
            page.route('**/api/intel?*',lambda route:route.abort())
            page.locator('#intel-search').click()
            expect(page.locator('#intel-status')).to_contain_text('无法连接')
            expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false')
            expect(page.locator('#intel-retry')).to_be_visible()
            expect(page.locator('#intel-fetch')).to_be_enabled()
            page.unroute('**/api/intel?*')
            page.locator('#intel-retry').click();expect(page.locator('#intel-status')).to_contain_text('本地搜索完成')
            check('empty_query_results_network_failure_not_stuck_retry_recovers')
            page.locator('#intel-query').fill('五粮液')
            with page.expect_response(lambda r:'/api/intel/fetch' in r.url and r.request.method=='POST',timeout=240000) as response:
                page.locator('#intel-fetch').click()
            other=response.value.json()
            expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false',timeout=30000)
            assert other['stock_code']=='000858' and other['total']==10
            expect(page.locator('.intel-detail-kicker')).to_contain_text('000858')
            query('000858');expect(page.locator('.intel-item')).to_have_count(10)
            check('another_stock_live_name_collection_and_code_query')
            query('600519')
            for width in [1920,1440,1024,768,390,320]:
                page.set_viewport_size({'width':width,'height':1000 if width>680 else 844})
                page.wait_for_timeout(200)
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),width
                assert page.locator('#intel-detail').evaluate('(el)=>el.scrollWidth<=el.clientWidth+1'),width
            page.set_viewport_size({'width':390,'height':844})
            page.locator('#intel').screenshot(path=folder/'mobile-workspace.png')
            page.locator('#intel-detail').scroll_into_view_if_needed()
            page.screenshot(path=folder/'mobile-detail.png')
            page.set_viewport_size({'width':1440,'height':1100})
            page.locator('#theme').click();expect(page.locator('body')).to_have_class('dark')
            page.locator('#intel').screenshot(path=folder/'dark-workspace.png')
            page.locator('#theme').click()
            page.goto(base);expect(page.locator('#stock-meta')).to_contain_text('AAPL')
            page.screenshot(path=folder/'home-unchanged.png')
            check('responsive_320_to_1920_theme_and_original_home')
            assert not errors,errors
            # Expected browser console network errors only from deliberate route.abort above.
            result.update(first=first,second=second,other=other,page_errors=errors,console=consoles,
                          requests=calls,request_failures=failed,
                          protected_hashes_unchanged=hashes=={str(x.relative_to(ROOT)):hashlib.sha256(x.read_bytes()).hexdigest() for x in protected})
            assert result['protected_hashes_unchanged']
            browser.close()
        # Existing full market regression against the very same live local server.
        market=subprocess.run([sys.executable,'tests/e2e.py',base],cwd=ROOT,env=os.environ.copy(),capture_output=True,text=True,encoding='utf-8',errors='replace')
        (folder/'market_e2e.txt').write_text(market.stdout+'\n'+market.stderr,encoding='utf-8')
        assert market.returncode==0,market.stdout+market.stderr
        result['checks'].append('existing_full_market_browser_regression_pass')
        result['passed']=True
        print('PASS existing_full_market_browser_regression_pass',flush=True)
    except Exception as exc:
        result['exception']=f'{type(exc).__name__}: {exc}'
        raise
    finally:
        server.terminate();server.wait(timeout=10);log.close()
        write(folder/'browser_results.json',result)
        print('PRIVATE RESULTS',folder,flush=True)


if __name__=='__main__':run()
