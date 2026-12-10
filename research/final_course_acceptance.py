"""Final course browser acceptance with a new private database and real CNINFO data."""
import json
import os
import sqlite3
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'research'))
from cold_start_live_api_experiment import launch_server, stop_server, db_state


def run():
    folder = ROOT / '.run' / 'final-course' / datetime.now().strftime('%Y%m%d-%H%M%S')
    folder.mkdir(parents=True)
    db = folder / 'course.sqlite3'
    server, log, base, _ = launch_server(db, folder / 'external-requests.jsonl', False)
    result = {'base': base, 'database': str(db), 'initial': db_state(db), 'page_errors': []}
    fetches = []
    try:
        assert result['initial']['document_count'] == 0
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(viewport={'width': 1680, 'height': 1200})
            page.on('pageerror', lambda error: result['page_errors'].append(str(error)))
            def capture(response):
                if response.url.endswith('/api/intel/fetch'):
                    fetches.append({'status': response.status, 'body': response.json()})
            page.on('response', capture)
            page.goto(base, wait_until='networkidle')
            page.locator('#symbol').fill('600519')
            expect(page.locator('#suggestions .suggestion-option').filter(has_text='600519')).to_be_visible(timeout=45000)
            page.locator('#suggestions .suggestion-option').filter(has_text='600519').click()
            expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy', 'false', timeout=300000)
            assert fetches and fetches[0]['status'] == 200
            first = fetches[0]['body']
            assert first['new'] >= 10, first
            sid = first['security_id']
            data = page.request.get(base + '/api/intel?' + urlencode({'scope':'stock', 'market':'CN_A', 'security_id':sid, 'limit':100})).json()
            items = data['items']
            assert data['total'] >= 10 and all(i['security_id'] == sid for i in items)
            eligible = [i for i in items if i['parse_status']=='extracted' and i['raw_content'] and i['clean_content'] and i['raw_content'] != i['clean_content']]
            assert eligible, 'No real cleaned/uncleaned difference found in this source page'
            chosen = max(eligible, key=lambda i: len(i['raw_content']) - len(i['clean_content']))
            page.locator(f'.intel-item[data-document-id="{chosen["id"]}"]').click()
            page.locator('#intel-text-disclosure > summary').click()
            expect(page.locator('#intel-raw')).to_have_text(chosen['raw_content'])
            expect(page.locator('#intel-clean')).to_have_text(chosen['clean_content'])
            page.locator('#intel-text-disclosure').scroll_into_view_if_needed()
            page.locator('#intel-detail').evaluate('(element)=>element.scrollTop=element.scrollHeight')
            page.locator('#intel-text-disclosure').screenshot(path=str(folder/'600519-raw-clean.png'), animations='disabled')
            page.locator('#intel').screenshot(path=str(folder/'600519-workbench.png'), animations='disabled')
            result['showcase'] = {'id':chosen['id'], 'source_item_id':chosen['source_item_id'], 'title':chosen['title'],
                'published_at':chosen['published_at'], 'pdf_url':chosen['url'], 'raw_length':len(chosen['raw_content']),
                'clean_length':len(chosen['clean_content']), 'cleaning_actions':chosen.get('cleaning_actions',[]),
                'screenshots':[str(folder/'600519-raw-clean.png'),str(folder/'600519-workbench.png')]}
            page.locator('#intel-fetch').click()
            expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false',timeout=300000)
            second=fetches[-1]['body']
            assert second['new']==0 and second['duplicate']>=10, second
            result['fetches']=[{k:r['body'].get(k) for k in ('source','security_id','stock_code','total','source_total','new','duplicate','failed','cache_hit')} for r in fetches]
            page.locator('#intel-sort').select_option('relevance')
            expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false')
            ranking=page.request.get(base+'/api/intel?'+urlencode({'scope':'stock','market':'CN_A','security_id':sid,'sort':'relevance','keywords':'业绩说明会|董事会'})).json()
            scores=[i['relevance_score'] for i in ranking['items']]
            assert scores==sorted(scores,reverse=True)
            assert all(i['relevance_breakdown']['popularity']['status']=='not_available' for i in ranking['items'])
            result['ranking']=[{'id':i['id'],'score':i['relevance_score'],'breakdown':i['relevance_breakdown']} for i in ranking['items']]
            keyword='董事会'
            keyword_data=page.request.get(base+'/api/intel?'+urlencode({'query':keyword})).json()
            assert keyword_data['total']>0
            result['keyword']={'query':keyword,'total':keyword_data['total'],'scope':'local_collected_text_only'}
            for width in (1680,1024,768,390):
                page.set_viewport_size({'width':width,'height':1000})
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'),width
            result['responsive_widths']=[1680,1024,768,390]
            browser.close()
        # Execute the existing Mock market browser checks against the same running service.
        env=os.environ.copy();env['PYTHONUTF8']='1'
        regression=subprocess.run([sys.executable,'tests/e2e.py',base],cwd=ROOT,env=env,capture_output=True,text=True,encoding='utf-8',timeout=180)
        (folder/'market-e2e.txt').write_text(regression.stdout+regression.stderr,encoding='utf-8')
        result['market_e2e_exit_code']=regression.returncode
        assert regression.returncode==0, regression.stderr[-1500:]
        with sqlite3.connect(db) as conn:
            both=conn.execute("SELECT count(*) FROM intel_documents WHERE raw_content<>'' AND clean_content<>''").fetchone()[0]
            result['persisted_raw_and_clean_count']=both
        result['final_database']=db_state(db)
        assert not result['page_errors']
        result['passed']=True
    except Exception as exc:
        result['passed']=False;result['error']=f'{type(exc).__name__}: {exc}'
        raise
    finally:
        stop_server(server,log)
        (folder/'results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps({'passed':result.get('passed'),'folder':str(folder),'database':result.get('final_database'),
            'showcase':result.get('showcase'),'fetches':result.get('fetches'),'market_e2e_exit_code':result.get('market_e2e_exit_code'),
            'page_errors':result['page_errors'],'error':result.get('error')},ensure_ascii=True,indent=2))


if __name__=='__main__':run()
