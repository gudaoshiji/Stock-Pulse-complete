"""Repeat acquisition through the browser on an existing isolated cold-start DB."""
import json
import sqlite3
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
import cold_start_live_api_experiment as experiment

OUT=experiment.OUT


def run(db: Path,codes: list[str]):
    trace=OUT/'idempotence-external-requests.jsonl'
    if trace.exists():trace.unlink()
    proc,log,base,server_log=experiment.launch_server(db,trace,False)
    records=[];errors=[]
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True);page=browser.new_page()
            page.on('pageerror',lambda error:errors.append(str(error)))
            for code in codes:
                responses=[]
                def capture(response):
                    if response.url.endswith('/api/intel/fetch'):
                        try:responses.append({'status':response.status,'body':response.json() if response.status==200 else response.text()})
                        except Exception:pass
                page.on('response',capture)
                page.goto(base,wait_until='domcontentloaded') if page.url=='about:blank' else None
                page.locator('#symbol').fill(code)
                expect(page.locator('#suggestions .suggestion-option').filter(has_text=code).first).to_be_visible(timeout=45000)
                page.locator('#suggestions .suggestion-option').filter(has_text=code).first.click()
                expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false',timeout=300000)
                auto=next((r['body'] for r in reversed(responses) if isinstance(r.get('body'),dict)),None)
                page.locator('#intel-fetch').click()
                expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false',timeout=300000)
                manual=next((r['body'] for r in reversed(responses) if isinstance(r.get('body'),dict) and not r['body'].get('cache_hit')),None)
                with sqlite3.connect(db) as conn:
                    identity=conn.execute('SELECT security_id FROM intel_documents WHERE stock_code=? LIMIT 1',(code,)).fetchone()
                record={'code':code,'selected_security_id':identity[0] if identity else None,
                        'auto_cache_hit':(auto or {}).get('cache_hit'),'manual_http_status':200 if manual else None,
                        'manual_new':(manual or {}).get('new'),'manual_duplicate':(manual or {}).get('duplicate'),
                        'manual_failed':(manual or {}).get('failed'),'manual_source_total':(manual or {}).get('source_total'),
                        'idempotent':bool(manual and manual.get('new')==0 and manual.get('duplicate',0)>0)}
                records.append(record);page.remove_listener('response',capture)
            browser.close()
    finally:experiment.stop_server(proc,log)
    result={'passed':all(x['idempotent'] for x in records) and not errors,'db':str(db),'records':records,'browser_errors':errors,
            'external_trace':str(trace),'server_log':str(server_log),'db_after':experiment.db_state(db)}
    path=OUT/'idempotence-results.json';path.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=True,indent=2))
    return result


if __name__=='__main__':run(Path(sys.argv[1]),sys.argv[2:])
