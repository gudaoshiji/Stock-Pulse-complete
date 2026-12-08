"""Desktop/mobile UX and live CNINFO candidate verification against local Stock Pulse."""
import json
import os
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parents[1]
BASE=os.getenv('STOCK_PULSE_URL','http://127.0.0.1:8000').rstrip('/')
OUT=ROOT/'.run'/'stock-pulse-ux'
OUT.mkdir(parents=True,exist_ok=True)

def run():
    checks=[];errors=[];api_calls=[];intel_responses=[]
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        page=browser.new_page(viewport={'width':1440,'height':1000})
        page.on('pageerror',lambda error:errors.append(str(error)))
        page.on('request',lambda req:api_calls.append((req.method,req.url)) if '/api/intel' in req.url else None)
        def capture_response(response):
            if '/api/intel?' in response.url and response.status==200:
                try:intel_responses.append((response.url,response.json()))
                except Exception:pass
        page.on('response',capture_response)
        page.goto(BASE,wait_until='networkidle')
        expect(page.locator('#stock-meta')).to_contain_text('AAPL')
        expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false')
        expect(page.locator('#intel-feed')).to_contain_text('选择一只股票后')
        expect(page.locator('.intel-item')).to_have_count(0)
        expect(page.locator('#intel-toolbar')).to_be_hidden()
        assert not page.locator('#intel-diagnostics').evaluate('(n)=>n.open')
        assert not any(method=='GET' and '/api/intel?' in url for method,url in api_calls),'No mixed history query on page load'
        page.locator('#intel').screenshot(path=OUT/'unselected-security-guide.png',animations='disabled',style='.top{visibility:hidden!important}')
        checks.append('default-view-is-empty-guide-and-does-not-query-all-history')

        before=len(api_calls)
        page.locator('#search-form').evaluate('(f)=>f.requestSubmit()')
        expect(page.locator('#notice')).to_contain_text('请输入')
        assert len(api_calls)==before,'Empty top search must not query or collect'
        checks.append('empty-global-search-does-not-trigger-request')

        # This request is live CNINFO security search, not the small Mock quote catalog.
        page.locator('#symbol').fill('贵州茅台')
        expect(page.locator('#suggestions')).to_contain_text('贵州茅台',timeout=30000)
        candidate=page.locator('#suggestions button').filter(has_text='贵州茅台').first
        expect(candidate).to_contain_text('上交所')
        candidate.click()
        expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false',timeout=240000)
        expect(page.locator('.intel-item').first).to_contain_text('贵州茅台')
        expect(page.locator('#intel-detail')).to_contain_text('600519')
        expect(page.locator('#intel-count')).to_contain_text('600519')
        list_result=next((data for url,data in reversed(intel_responses) if 'security_id=CN_A%3ASSE%3A600519' in url),None)
        assert list_result and list_result['items'],'Selected stock list must be filtered by exact security_id'
        assert all(row['security_id']=='CN_A:SSE:600519' for row in list_result['items']),'No other market/security may leak into selected stock results'
        assert any(method=='POST' and '/api/intel/securities/search' in url for method,url in api_calls)
        assert not any(method=='POST' and url.endswith('/api/intel/fetch') for method,url in api_calls),'Existing local news should prevent redundant collection'
        expect(page.locator('#intel-fetch')).to_be_visible()
        expect(page.locator('.intel-relevance-badge').first).to_contain_text('相关')
        checks.append('live-candidate-loads-exact-security-and-explainable-scores')

        page.locator('#intel-sort').select_option('relevance')
        expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false')
        expect(page.locator('.intel-relevance-badge').first).to_be_visible()
        ranked=next((data for url,data in reversed(intel_responses) if 'sort=relevance' in url),None)
        assert ranked and all('relevance_breakdown' in row and 'freshness_score' in row for row in ranked['items'])
        scores=[row['relevance_score'] for row in ranked['items']]
        assert scores==sorted(scores,reverse=True)
        assert all(row['relevance_breakdown']['popularity']['status']=='not_available' for row in ranked['items'])
        checks.append('relevance-sort-is-descending-and-explains-evidence-without-fake-heat')

        page.locator('#symbol').fill('万达')
        expect(page.locator('#suggestions button').nth(2)).to_be_visible(timeout=30000)
        assert page.locator('#suggestions button').count()>=3
        expect(page.locator('#suggestions')).to_contain_text('深交所')
        expect(page.locator('#suggestions')).to_contain_text('北交所')
        expect(page.locator('#suggestions')).to_contain_text('港交所')
        checks.append('ambiguous-name-presents-distinct-real-market-candidates')

        page.locator('.intel-item').first.click()
        expect(page.locator('#intel-detail')).to_contain_text('打开原始公告')
        expect(page.locator('#intel-text-disclosure')).not_to_have_attribute('open','')
        page.locator('#intel-text-disclosure > summary').click()
        expect(page.locator('#intel-text-disclosure')).to_have_attribute('open','')
        assert page.locator('#intel-raw').text_content() and page.locator('#intel-clean').text_content()
        page.locator('#intel').screenshot(path=OUT/'selected-security-detail.png',animations='disabled',style='.top{visibility:hidden!important}')
        checks.append('article-detail-and-collapsible-raw-clean-comparison')

        # Keyword search uses the local information index and never falls back to fabricated news.
        before_fetch=sum(method=='POST' and url.endswith('/api/intel/fetch') for method,url in api_calls)
        page.locator('#symbol').fill('pulse无匹配关键词测试')
        page.locator('#search-form button[type=submit]').click()
        expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false',timeout=30000)
        expect(page.locator('#intel-feed')).to_contain_text('没有找到与搜索词相关的已采集资讯')
        assert sum(method=='POST' and url.endswith('/api/intel/fetch') for method,url in api_calls)==before_fetch
        checks.append('ordinary-keyword-search-is-local-only')

        page.locator('#watch').scroll_into_view_if_needed()
        expect(page.locator('#directory-status')).to_contain_text('不是完整证券目录')
        page.locator('[data-directory-market="HK"]').click()
        expect(page.locator('#directory-status')).to_contain_text('港股')
        expect(page.locator('#directory-status')).to_contain_text('Mock')
        page.locator('[data-directory-market="CN"]').click()
        page.locator('[data-board="STAR"]').click()
        expect(page.locator('#directory-status')).to_contain_text('完整证券目录尚未获得')
        assert all('Mock样本' in page.locator('.watch').nth(i).inner_text() for i in range(page.locator('.watch').count()))
        checks.append('market-and-board-browsing-states-do-not-claim-complete-directory')

        for width in (1440,1024,768,390,320):
            page.set_viewport_size({'width':width,'height':850})
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),f'horizontal overflow at {width}'
        page.set_viewport_size({'width':390,'height':844})
        page.locator('#intel').scroll_into_view_if_needed()
        page.locator('#intel').screenshot(path=OUT/'mobile-information-feed.png',animations='disabled',style='.top{visibility:hidden!important}')
        checks.append('desktop-and-mobile-layouts-no-horizontal-overflow')
        assert not errors,errors
        browser.close()
    result={'passed':True,'base':BASE,'checks':checks,'page_errors':errors,'screenshots':[str(path) for path in sorted(OUT.glob('*.png'))]}
    (OUT/'results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':run()
