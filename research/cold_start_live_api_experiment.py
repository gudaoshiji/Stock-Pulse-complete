"""Independent empty-database browser experiment for real CNINFO acquisition.

Creates isolated SQLite databases and ports. It records external CNINFO metadata
requests at runtime, exercises the normal browser UI, never uses the playable DB,
and can put urllib behind a deliberately unreachable proxy for the offline control.
"""
from __future__ import annotations

import json
import os
import random
import socket
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

# Candidate pools exclude every code already present in the 2026-12-10 manual DB
# and the prior 70-code coverage sample. A fixed seed makes the random sample auditable.
POOLS={
    'sse_main':['600000','600015','600016','600019','600028','600031','600048','600061','600066','600085'],
    'szse_main':['000783','000786','000895','001896','002001','002003','002049','002085','002179','003035'],
    'chinext':['300014','300033','300122','300347','300408','300413','300595','300661','301095','301155'],
    'star':['688099','688126','688200','688303','688332','688363','688396','688418','688478','688498'],
}
EXPECTED={'sse_main':('CN_A','SSE'),'szse_main':('CN_A','SZSE'),
          'chinext':('CN_A','SZSE'),'star':('CN_A','SSE')}
SEED=20261210
OUT=ROOT/'.run'/'cold-start-live-api'


def utc_now():return datetime.now(timezone.utc).isoformat()


def write_trace(path: Path, record: dict):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('a',encoding='utf-8') as stream:
        stream.write(json.dumps(record,ensure_ascii=False)+'\n')


def reserve_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        return sock.getsockname()[1]


def launch_server(db: Path, trace: Path, offline: bool):
    port=reserve_port()
    env=os.environ.copy()
    env['A_SHARE_INTEL_DB']=str(db.resolve())
    env['CNINFO_EXPERIMENT_TRACE']=str(trace.resolve())
    if offline:
        env['CNINFO_EXPERIMENT_OFFLINE']='1'
        env['HTTP_PROXY']='http://127.0.0.1:9'
        env['HTTPS_PROXY']='http://127.0.0.1:9'
        env['ALL_PROXY']='http://127.0.0.1:9'
        env['http_proxy']='http://127.0.0.1:9'
        env['https_proxy']='http://127.0.0.1:9'
        env['all_proxy']='http://127.0.0.1:9'
        env['NO_PROXY']='127.0.0.1,localhost'
        env['no_proxy']='127.0.0.1,localhost'
    log_path=trace.with_suffix('.server.log')
    log=log_path.open('w',encoding='utf-8')
    command=[sys.executable,str(Path(__file__).resolve()),'--serve',str(port)]
    proc=subprocess.Popen(command,cwd=ROOT,env=env,stdout=log,stderr=log)
    base=f'http://127.0.0.1:{port}'
    for _ in range(150):
        if proc.poll() is not None:raise RuntimeError(f'experiment server exited; see {log_path}')
        try:
            with urlopen(base+'/api/v1/health',timeout=1) as response:
                if response.status==200:return proc,log,base,log_path
        except OSError:time.sleep(.2)
    proc.terminate();raise TimeoutError(f'experiment server failed to start; see {log_path}')


def stop_server(proc,log):
    proc.terminate()
    try:proc.wait(timeout=8)
    except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=5)
    log.close()


def initialize_empty_db(path: Path):
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():path.unlink()
    with sqlite3.connect(path) as conn:conn.execute('PRAGMA journal_mode=DELETE')
    with sqlite3.connect(path) as conn:
        count=conn.execute("SELECT count(*) FROM sqlite_master WHERE type='table'").fetchone()[0]
        return {'file_bytes':path.stat().st_size,'user_table_count_before_start':count,
                'integrity_before_start':conn.execute('PRAGMA integrity_check').fetchone()[0]}


def db_state(path: Path):
    with sqlite3.connect(path) as conn:
        tables={x[0] for x in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        count=conn.execute('SELECT count(*) FROM intel_documents').fetchone()[0] if 'intel_documents' in tables else 0
        statuses=dict(conn.execute('SELECT parse_status,count(*) FROM intel_documents GROUP BY parse_status')) if 'intel_documents' in tables else {}
        return {'document_count':count,'parse_status_counts':statuses,
                'integrity':conn.execute('PRAGMA integrity_check').fetchone()[0]}


def choose_sample():
    rng=random.Random(SEED);selected=[]
    for board,codes in POOLS.items():
        selected.extend({'board':board,'code':code} for code in rng.sample(codes,5))
    rng.shuffle(selected)
    return selected


def browser_offline(base: str):
    result={'passed':False,'security_query':'601318','external_network_unavailable':True,
            'checks':[],'requests':[],'browser_errors':[]}
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True);page=browser.new_page()
        page.on('pageerror',lambda error:result['browser_errors'].append(str(error)))
        page.on('request',lambda request:result['requests'].append({'method':request.method,'url':request.url}) if '/api/intel' in request.url else None)
        page.goto(base,wait_until='domcontentloaded')
        page.locator('#symbol').fill('601318')
        page.locator('#search-form').evaluate('(form)=>form.requestSubmit()')
        expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false',timeout=30000)
        expect(page.locator('#intel-status')).to_contain_text('本地')
        assert page.locator('.intel-item').count()==0
        assert page.locator('#intel-more').is_hidden()
        assert not page.locator('#market').get_attribute('data-unavailable')
        page.screenshot(path=str(OUT/'offline-empty-database.png'),full_page=True)
        result['checks'].append('offline_search_returns_no_preset_news_or_security_history')
        browser.close()
    result['browser_errors'].sort();result['passed']=not result['browser_errors']
    return result


def browser_online(base: str, selected: list[dict]):
    result={'passed':False,'base':base,'sample_seed':SEED,'records':[],'browser_errors':[],'network_requests':[]}
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        page=browser.new_page(viewport={'width':1440,'height':1000})
        page.on('pageerror',lambda error:result['browser_errors'].append(str(error)))
        page.on('request',lambda request:result['network_requests'].append({'method':request.method,'url':request.url,'post_data':request.post_data}) if '/api/' in request.url else None)
        page.goto(base,wait_until='domcontentloaded')
        for index,sample in enumerate(selected,1):
            code=sample['code'];board=sample['board'];record={'index':index,'board':board,'input_code':code}
            response_data=[]
            def on_response(response):
                if '/api/intel/securities/search' in response.url and response.status==200:
                    try:response_data.append({'kind':'security_search','status':response.status,'body':response.json()})
                    except Exception:pass
                elif response.url.endswith('/api/intel/fetch'):
                    try:response_data.append({'kind':'fetch','status':response.status,'body':response.json() if response.status==200 else response.text()})
                    except Exception:response_data.append({'kind':'fetch','status':response.status,'body_text':response.text()[:500]})
                elif '/api/intel?' in response.url and response.status==200:
                    try:response_data.append({'kind':'list','status':response.status,'url':response.url,'body':response.json()})
                    except Exception:pass
            page.on('response',on_response)
            try:
                page.locator('#symbol').fill(code)
                expect(page.locator('#suggestions .suggestion-option').first).to_be_visible(timeout=45000)
                candidates=page.locator('#suggestions .suggestion-option').all_inner_texts()
                record['candidate_texts']=candidates
                chosen=page.locator('#suggestions .suggestion-option').filter(has_text=code).first
                if chosen.count()==0:
                    record.update(security_identification='failed',announcement_collection='not_attempted',
                                  body_extraction='not_attempted',frontend_display_count=0,reason='sample_code_missing_from_live_candidate_list')
                    continue
                chosen.click()
                expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false',timeout=300000)
                expect(page.locator('#intel-count')).to_contain_text(code)
                api=next((x['body'] for x in reversed(response_data) if x['kind']=='security_search'),None)
                fetch=next((x for x in reversed(response_data) if x['kind']=='fetch'),None)
                listing=next((x['body'] for x in reversed(response_data) if x['kind']=='list'),None)
                items=listing.get('items',[]) if listing else []
                record.update(security_identification='success' if api and any(i['stock_code']==code for i in api.get('items',[])) else 'failed',
                              selected_security_id=next((i['security_id'] for i in (api or {}).get('items',[]) if i['stock_code']==code),None),
                              selected_candidate=next((i for i in (api or {}).get('items',[]) if i['stock_code']==code),None),
                              external_fetch_http_status=fetch['status'] if fetch else None,
                              source_response_total=(fetch or {}).get('body',{}).get('source_total') if fetch and isinstance(fetch.get('body'),dict) else None,
                              source_page_metadata_count=(fetch or {}).get('body',{}).get('total') if fetch and isinstance(fetch.get('body'),dict) else None,
                              database_new_count=(fetch or {}).get('body',{}).get('new') if fetch and isinstance(fetch.get('body'),dict) else None,
                              database_duplicate_count=(fetch or {}).get('body',{}).get('duplicate') if fetch and isinstance(fetch.get('body'),dict) else None,
                              database_failed_count=(fetch or {}).get('body',{}).get('failed') if fetch and isinstance(fetch.get('body'),dict) else None,
                              frontend_api_list_total=listing.get('total') if listing else None,
                              frontend_api_page_count=len(items),frontend_dom_display_count=page.locator('.intel-item').count(),
                              body_extracted_count=sum(1 for item in items if item.get('parse_status')=='extracted' and item.get('clean_content')),
                              frontend_items_with_clean_body=sum(1 for item in items if item.get('parse_status')=='extracted' and item.get('clean_content')),
                              frontend_items_with_low_quality_placeholder=sum(1 for item in items if item.get('parse_status')=='low_quality'),
                              body_low_quality_count=sum(1 for item in items if item.get('parse_status')=='low_quality'),
                              body_empty_count=sum(1 for item in items if item.get('parse_status')=='empty_text'),
                              page_errors_for_security=[])
                record['announcement_collection']='success' if record['external_fetch_http_status']==200 else 'failed'
                record['body_extraction']='partial' if record['body_extracted_count'] and (record['body_low_quality_count'] or record['body_empty_count']) else 'success' if record['body_extracted_count'] else 'failed'
                if record['security_identification']=='success' and record['announcement_collection']=='success' and index%5==0:
                    page.screenshot(path=str(OUT/f'online-{code}.png'),full_page=True)
            except Exception as exc:
                record.update(security_identification=record.get('security_identification','browser_step_failed'),
                              announcement_collection=record.get('announcement_collection','failed'),
                              frontend_dom_display_count=page.locator('.intel-item').count(),exception=f'{type(exc).__name__}: {exc}')
            finally:
                page.remove_listener('response',on_response)
                result['records'].append(record)
                print(f"[{index}/{len(selected)}] {board} {code}: {record.get('security_identification')} / {record.get('announcement_collection')} / DOM={record.get('frontend_dom_display_count')}",flush=True)
        # Force a same-page manual re-fetch for two securities. It bypasses the
        # automatic freshness window and should insert zero duplicates.
        for code in [r['code'] for r in selected[:2]]:
            fetch_results=[]
            def capture_manual_fetch(response):
                if response.url.endswith('/api/intel/fetch'):
                    try:fetch_results.append({'http_status':response.status,'body':response.json() if response.status==200 else response.text()})
                    except Exception:fetch_results.append({'http_status':response.status,'body_text':response.text()[:500]})
            page.on('response',capture_manual_fetch)
            try:
                page.locator('#symbol').fill(code);expect(page.locator('#suggestions .suggestion-option').filter(has_text=code).first).to_be_visible(timeout=45000)
                page.locator('#suggestions .suggestion-option').filter(has_text=code).first.click()
                expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false',timeout=300000)
                page.locator('#intel-fetch').click();expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false',timeout=300000)
                manual=next((x['body'] for x in reversed(fetch_results) if x.get('http_status')==200 and isinstance(x.get('body'),dict) and not x['body'].get('cache_hit')),None)
                check={'code':code,'http_status':next((x['http_status'] for x in reversed(fetch_results) if isinstance(x.get('body'),dict) and not x['body'].get('cache_hit')),None),
                       'new':manual.get('new') if manual else None,'duplicate':manual.get('duplicate') if manual else None,
                       'failed':manual.get('failed') if manual else None,'source_total':manual.get('source_total') if manual else None,
                       'idempotent':bool(manual and manual.get('new')==0 and manual.get('duplicate',0)>0)}
                result.setdefault('idempotence_checks',[]).append(check)
                if not check['idempotent']:result.setdefault('idempotence_errors',[]).append(check)
            except Exception as exc:result.setdefault('idempotence_errors',[]).append({'code':code,'error':str(exc)})
            finally:page.remove_listener('response',capture_manual_fetch)
        assert not result['browser_errors'],result['browser_errors']
        browser.close()
    result['passed']=not result.get('idempotence_errors') and len(result['records'])==len(selected)
    return result


def instrumented_server(port: int):
    from backend.app.intel.adapter import CNINFOAdapter,SourceError
    trace=Path(os.environ['CNINFO_EXPERIMENT_TRACE'])
    original_request=CNINFOAdapter._request.__func__
    def request(cls,url,form):
        record={'at':utc_now(),'url':url,'method':'POST','params':dict(form)}
        try:
            raw=original_request(cls,url,form);record['http_status']=200
            if os.getenv('CNINFO_EXPERIMENT_OFFLINE')=='1':
                record.update(result='unexpected_external_network_access',error='the isolated offline proxy unexpectedly allowed the request')
                write_trace(trace,record)
                return raw
            try:
                payload=json.loads(raw.decode('utf-8'))
                if isinstance(payload,list):
                    record.update(response_type='security_candidates',response_count=len(payload),
                                  response_items=[{k:item.get(k) for k in ('code','zwjc','category','orgId')} for item in payload if isinstance(item,dict)])
                elif isinstance(payload,dict):
                    rows=payload.get('announcements')
                    record.update(response_type='announcements',source_total=payload.get('totalAnnouncement'),
                                  response_count=len(rows) if isinstance(rows,list) else None,
                                  response_items=[{k:item.get(k) for k in ('announcementId','announcementTitle','announcementTime','secCode','adjunctUrl')} for item in rows[:10] if isinstance(item,dict)] if isinstance(rows,list) else [])
            except Exception as exc:record['response_parse_error']=type(exc).__name__
            write_trace(trace,record);return raw
        except Exception as exc:
            record.update(http_status=getattr(getattr(exc,'code',None),'real',None),result='request_failed',error=f'{type(exc).__name__}: {str(exc)[:250]}')
            write_trace(trace,record);raise
    CNINFOAdapter._request=classmethod(request)
    import uvicorn
    uvicorn.run('backend.app.main:app',host='127.0.0.1',port=port,log_level='warning')


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    sample=choose_sample()
    (OUT/'sample-selection.json').write_text(json.dumps({'seed':SEED,'pools':POOLS,'selected':sample},ensure_ascii=False,indent=2),encoding='utf-8')
    offline_db=OUT/'offline-empty.sqlite3';online_db=OUT/'online-empty.sqlite3'
    offline_initial=initialize_empty_db(offline_db);online_initial=initialize_empty_db(online_db)
    # Offline first: fresh empty DB and an unreachable HTTPS proxy. API requests to
    # localhost bypass the proxy; external urllib requests cannot connect.
    off_trace=OUT/'offline-external-requests.jsonl'
    proc,log,base,off_log=launch_server(offline_db,off_trace,True)
    try:
        offline_result=browser_offline(base)
        offline_db_state=db_state(offline_db)
    finally:stop_server(proc,log)
    # Online run uses another brand-new database and a direct source connection.
    online_trace=OUT/'online-external-requests.jsonl'
    proc,log,base,on_log=launch_server(online_db,online_trace,False)
    try:
        online_result=browser_online(base,sample)
        online_db_state=db_state(online_db)
    finally:stop_server(proc,log)
    adapter_trace=[json.loads(line) for line in online_trace.read_text(encoding='utf-8').splitlines() if line.strip()]
    mapped=[]
    for record in online_result['records']:
        code=record['input_code'];matches=[x for x in adapter_trace if x.get('params',{}).get('keyWord')==code]
        announcement=[x for x in adapter_trace if x.get('response_type')=='announcements' and x.get('params',{}).get('stock','').startswith(code+',')]
        record['external_request_trace']=[{'url':x['url'],'params':x.get('params'),'http_status':x.get('http_status'),
                 'response_type':x.get('response_type'),'response_count':x.get('response_count'),'source_total':x.get('source_total'),
                 'error':x.get('error')} for x in matches+announcement]
        mapped.append(record)
    report={'created_at':utc_now(),'git_commit':'ea9cb9d','sample_seed':SEED,
            'scope':'20 board-stratified previously uncollected SSE/SZSE A shares; only normal browser flows; announcements at most one 10-item page per security; no separate bulk PDF download',
            'sample_counts':{board:sum(1 for x in sample if x['board']==board) for board in POOLS},
            'offline':{'database':str(offline_db),'initial_database':offline_initial,'browser':offline_result,'database_after':offline_db_state,
                       'external_trace':str(off_trace),'server_log':str(off_log)},
            'online':{'database':str(online_db),'initial_database':online_initial,'browser':online_result,'database_after':online_db_state,
                      'external_trace':str(online_trace),'server_log':str(on_log),'records':mapped},
            'security_identification_successes':sum(r.get('security_identification')=='success' for r in mapped),
            'announcement_collection_successes':sum(r.get('announcement_collection')=='success' for r in mapped),
            'body_extraction_successes':sum(r.get('body_extraction') in ('success','partial') and r.get('body_extracted_count',0)>0 for r in mapped),
            'frontend_display_successes':sum(r.get('frontend_dom_display_count',0)>0 for r in mapped)}
    report_path=OUT/'report.json';report_path.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    summary={'report':str(report_path),'sample_counts':report['sample_counts'],
             'offline_empty_db':offline_db_state,'online_empty_db':online_initial,
             'online_database_after':online_db_state,
             'success_rates':{key:report[key] for key in ('security_identification_successes','announcement_collection_successes','body_extraction_successes','frontend_display_successes')},
             'per_security':[{'board':r['board'],'code':r['input_code'],'identify':r.get('security_identification'),
                              'fetch_http':r.get('external_fetch_http_status'),'source_total':r.get('source_response_total'),
                              'page_records':r.get('source_page_metadata_count'),'new':r.get('database_new_count'),
                              'failed':r.get('database_failed_count'),'shown':r.get('frontend_dom_display_count'),
                              'clean_bodies':r.get('body_extracted_count'),'reason':r.get('exception')} for r in mapped]}
    (OUT/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(summary,ensure_ascii=True,indent=2))


if __name__=='__main__' and len(sys.argv)>1 and sys.argv[1]=='--serve':
    instrumented_server(int(sys.argv[2]))
elif __name__=='__main__':main()
