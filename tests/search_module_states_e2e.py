"""Live browser regression for source-backed securities and independent Mock quotes."""
import json
import os
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parents[1]
BASE=os.getenv('STOCK_PULSE_URL','http://127.0.0.1:8000').rstrip('/')
OUT=ROOT/'.run'/'search-module-states'
OUT.mkdir(parents=True,exist_ok=True)


def run():
    checks=[];errors=[];api_requests=[]
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        page=browser.new_page(viewport={'width':1440,'height':1000})
        page.on('pageerror',lambda error:errors.append(str(error)))
        page.on('request',lambda request:api_requests.append(request.url) if '/api/' in request.url else None)
        page.goto(BASE,wait_until='domcontentloaded')

        def choose(query,code):
            page.locator('#symbol').fill(query)
            expect(page.locator('#suggestions')).to_contain_text(code,timeout=30000)
            page.locator('#suggestions .suggestion-option').filter(has_text=code).first.click()

        # A real source-backed security must be selectable although it is absent
        # from the Mock quote catalog. Its failed quote stays inside the market panel.
        choose('中国平安','601318')
        expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false',timeout=240000)
        expect(page.locator('#market-unavailable')).to_contain_text('行情数据暂未接入')
        expect(page.locator('#notice')).to_be_hidden()
        expect(page.locator('.chart-section')).to_be_hidden()
        expect(page.locator('.metrics-section')).to_be_hidden()
        expect(page.locator('#intel-count')).to_contain_text('601318')
        assert page.locator('.intel-item').count()>0
        assert any('security_id=CN_A%3ASSE%3A601318' in url for url in api_requests)
        page.screenshot(path=str(OUT/'pingan-recognized-quote-unavailable.png'),full_page=True)
        checks.append('601318_real_security_recognized_quote_unavailable_intel_visible')

        # The input displays company name plus code. Submitting it again must
        # normalize to the same code rather than querying the whole display string.
        page.locator('#search-form').evaluate('(form)=>form.requestSubmit()')
        expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false',timeout=240000)
        expect(page.locator('#market-unavailable')).to_contain_text('行情数据暂未接入')
        expect(page.locator('#notice')).to_be_hidden()
        expect(page.locator('#intel-count')).to_contain_text('601318')
        checks.append('resubmit_company_name_and_code_resolves_same_security')

        # Another non-Mock listing follows the same split state path.
        choose('300750','300750')
        expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false',timeout=240000)
        expect(page.locator('#market-unavailable')).to_contain_text('行情数据暂未接入')
        expect(page.locator('#notice')).to_be_hidden()
        expect(page.locator('#intel-count')).to_contain_text('300750')
        assert any('security_id=CN_A%3ASZSE%3A300750' in url for url in api_requests)
        checks.append('300750_real_security_does_not_inherit_quote_error')

        # A failing announcement request is reported only by the intelligence
        # module; it does not create or replace the market's no-quote state.
        page.route('**/api/intel/fetch',lambda route:route.abort())
        choose('601988','601988')
        expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false',timeout=60000)
        expect(page.locator('#intel-status')).to_contain_text('暂时无法更新，仍显示已有资讯。')
        expect(page.locator('#market-unavailable')).to_contain_text('行情数据暂未接入')
        expect(page.locator('#notice')).to_be_hidden()
        page.unroute('**/api/intel/fetch')
        checks.append('announcement_fetch_failure_stays_in_intelligence_status')

        # Original Mock symbols continue to render a coherent quote and history.
        choose('贵州茅台','600519')
        expect(page.locator('#stock-meta')).to_contain_text('600519',timeout=30000)
        expect(page.locator('#market-unavailable')).to_be_hidden()
        expect(page.locator('#price')).not_to_have_text('—')
        expect(page.locator('#chart')).to_have_attribute('aria-busy','false')
        checks.append('existing_mock_quote_and_history_still_work')

        assert not errors,errors
        browser.close()
    result={'passed':True,'base':BASE,'checks':checks,'page_errors':errors,
            'relevant_api_requests':[url for url in api_requests if '/api/intel' in url or '/api/v1/stocks/601318' in url or '/api/v1/stocks/300750' in url],
            'screenshots':[str(OUT/'pingan-recognized-quote-unavailable.png')]}
    (OUT/'results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=True,indent=2))


if __name__=='__main__':run()
