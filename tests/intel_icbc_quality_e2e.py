"""Read the real local HK 01398 document through the running Stock Pulse service."""
import json
import os
from pathlib import Path
import time

from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parents[1]
BASE=os.getenv('STOCK_PULSE_URL','http://127.0.0.1:8000').rstrip('/')
OUT=ROOT/'.run'/'actual-icbc-quality'
OUT.mkdir(parents=True,exist_ok=True)


def run():
    requests=[];errors=[];result={}
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        page=browser.new_page(viewport={'width':1440,'height':1000})
        page.on('pageerror',lambda error:errors.append(str(error)))
        page.on('request',lambda request:requests.append(request.url) if '/api/intel' in request.url else None)
        def pace_real_fetch(route):
            time.sleep(.7)
            route.continue_()
        page.route('**/api/intel/fetch',pace_real_fetch)
        page.goto(BASE,wait_until='domcontentloaded')
        page.locator('#symbol').fill('01398')
        expect(page.locator('#suggestions')).to_contain_text('工商银行',timeout=30000)
        candidate=page.locator('#suggestions button').filter(has_text='01398').first
        candidate.click()
        expect(page.locator('#search-form button[type=submit]')).to_contain_text('正在获取')
        expect(page.locator('#intel-status')).not_to_contain_text('正在')
        expect(page.locator('#intel-feed')).not_to_contain_text('本地暂无')
        expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false',timeout=240000)
        page.unroute('**/api/intel/fetch',pace_real_fetch)
        expect(page.locator('.intel-item')).to_have_count(20)
        target=page.locator('.intel-item').filter(has_text='海外监管公告').first
        expect(target).to_contain_text('正文需核对原文')
        target.click()
        expect(page.locator('#intel-detail')).to_contain_text('工商银行')
        expect(page.locator('#intel-detail')).to_contain_text('打开原始公告')
        page.locator('#intel-text-disclosure > summary').click()
        expect(page.locator('#intel-raw')).to_contain_text('异常字符')
        expect(page.locator('#intel-clean')).to_contain_text('暂无可用正文')
        page.screenshot(path=str(OUT/'icbc-01398-after.png'),full_page=True)
        api=page.request.get(BASE+'/api/intel?scope=stock&security_id=HK%3AHKEX%3A01398&market=HK')
        assert api.status==200
        data=api.json();target_item=next(item for item in data['items'] if item['id']==162)
        assert target_item['parse_status']=='low_quality'
        assert target_item['raw_content']=='' and target_item['raw_content_available'] is True
        assert target_item['clean_content']==''
        assert target_item['title']=='海外监管公告' and target_item['published_at'] and target_item['url']
        assert all(label['target']!='artificial_intelligence' for label in target_item['labels'])
        keyword=page.request.get(BASE+'/api/intel?scope=stock&security_id=HK%3AHKEX%3A01398&market=HK&query=%E4%BA%BA%E5%B7%A5%E6%99%BA%E8%83%BD')
        assert keyword.status==200 and keyword.json()['total']==0
        result={'passed':True,'security_id':'HK:HKEX:01398','db_document_id':162,
                'api_total':data['total'],'parse_status':target_item['parse_status'],
                'raw_body_redacted_from_api':target_item['raw_content']=='',
                'raw_retained_indicator':target_item['raw_content_available'],
                'clean_body_empty':target_item['clean_content']=='',
                'false_ai_label_absent':all(x['target']!='artificial_intelligence' for x in target_item['labels']),
                'ai_body_search_total':keyword.json()['total'],'page_errors':errors,
                'intelligence_requests':[url for url in requests if '/api/intel' in url],
                'screenshot':str(OUT/'icbc-01398-after.png')}
        assert not errors,errors
        browser.close()
    (OUT/'results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':
    run()
