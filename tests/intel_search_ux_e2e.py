"""Browser acceptance for search-first user-facing behavior on the local service."""
import json
import os
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parents[1]
BASE=os.getenv('STOCK_PULSE_URL','http://127.0.0.1:8000').rstrip('/')
OUT=ROOT/'.run'/'stock-pulse-ux'
OUT.mkdir(parents=True,exist_ok=True)

def run():
    checks=[];errors=[];intel_requests=[]
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        page=browser.new_page(viewport={'width':1440,'height':1050})
        page.on('pageerror',lambda error:errors.append(str(error)))
        page.on('request',lambda request:intel_requests.append(request.url) if '/api/intel' in request.url else None)
        page.goto(BASE,wait_until='networkidle')
        expect(page.locator('#stock-meta')).to_contain_text('AAPL')
        page.locator('nav a[href="#intel"]').click()
        expect(page.locator('#intel-feed')).to_contain_text('搜索你关注的市场信息')
        expect(page.locator('#intel-toolbar')).to_be_hidden()
        assert not intel_requests,'Initial page must not query or load the whole database'
        page.locator('#intel').screenshot(path=OUT/'initial-search-guide.png',animations='disabled',style='.top{visibility:hidden!important}')
        checks.append('initial-guide-does-not-load-database')

        page.locator('#intel-search').click()
        expect(page.locator('#intel-status')).to_contain_text('请输入')
        expect(page.locator('.intel-item')).to_have_count(0)
        assert not intel_requests,'Empty search must make no information request'
        checks.append('empty-search-is-blocked-with-prompt')

        page.locator('#intel-query').fill('600519')
        page.locator('#intel-search').click()
        expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false')
        expect(page.locator('.intel-item').first).to_be_visible()
        assert not any('/api/intel/fetch' in url for url in intel_requests),'Cached security should display without external fetch'
        expect(page.locator('#intel-diagnostics')).not_to_have_attribute('open','')
        expect(page.locator('.intel-item').first).to_contain_text('600519')
        expect(page.locator('.intel-item').first).to_contain_text('贵州茅台')
        page.locator('.intel-item').first.click()
        expect(page.locator('#intel-detail')).to_contain_text('打开原始公告')
        expect(page.locator('#intel-detail')).to_contain_text('贵州茅台')
        expect(page.locator('#intel-detail')).to_contain_text('北京时间')
        expect(page.locator('#intel-text-disclosure')).not_to_have_attribute('open','')
        page.locator('#intel').screenshot(path=OUT/'cached-security-results.png',animations='disabled',style='.top{visibility:hidden!important}')
        checks.append('cached-search-shows-summary-market-source-date-and-original-link')

        page.locator('#intel-text-disclosure > summary').click()
        expect(page.locator('#intel-text-disclosure')).to_have_attribute('open','')
        assert page.locator('#intel-raw').text_content() and page.locator('#intel-clean').text_content()
        page.locator('#intel').screenshot(path=OUT/'expanded-text-comparison.png',animations='disabled',style='.top{visibility:hidden!important}')
        checks.append('raw-and-clean-text-are-safe-and-collapsed-until-requested')

        page.set_viewport_size({'width':390,'height':844})
        page.locator('#intel').screenshot(path=OUT/'mobile-results.png',animations='disabled',style='.top{visibility:hidden!important}')
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        checks.append('mobile-layout-has-no-horizontal-overflow')

        # An unmatched ordinary keyword is not presented as an external news search.
        page.route('**/api/intel/fetch',lambda route:route.fulfill(status=404,content_type='application/json',body=json.dumps({'detail':'no security match'})))
        page.locator('#intel-query').fill('ux-test-unmatched-keyword')
        page.locator('#intel-search').click()
        expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false')
        expect(page.locator('#intel-status')).to_contain_text('关键词仅搜索已采集内容')
        expect(page.locator('#intel-feed')).to_contain_text('没有找到相关资讯')
        checks.append('unmatched-keyword-is-local-only-and-empty-state-is-clear')
        assert not errors,errors
        browser.close()
    result={'passed':True,'base':BASE,'checks':checks,'page_errors':errors,'screenshots':[str(p) for p in sorted(OUT.glob('*.png'))]}
    (OUT/'results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':run()
