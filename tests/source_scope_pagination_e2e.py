"""Browser check for source visibility, exact selected market, and empty pagination state."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parents[1]
BASE='http://127.0.0.1:8000'
OUT=ROOT/'.run'/'actual-source-filter'
OUT.mkdir(parents=True,exist_ok=True)


def run():
    errors=[];requests=[];fetches=[]
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        page=browser.new_page(viewport={'width':1440,'height':1000})
        page.on('pageerror',lambda error:errors.append(str(error)))
        page.on('request',lambda request:requests.append(request.url) if '/api/intel?' in request.url else None)
        def response_seen(response):
            if response.url.endswith('/api/intel/fetch') and response.status==200:
                fetches.append(response.json())
        page.on('response',response_seen)
        page.goto(BASE,wait_until='domcontentloaded')
        assert page.locator('#intel-source-filter').is_hidden()

        page.locator('#symbol').fill('02899.HK')
        expect(page.locator('#suggestions')).to_contain_text('02899',timeout=30000)
        page.locator('#suggestions .suggestion-option').filter(has_text='港交所').click()
        expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false',timeout=240000)
        assert page.locator('#intel-market-filter').is_hidden()
        expect(page.locator('#intel-count')).to_contain_text('港股')
        expect(page.locator('#intel-count')).to_contain_text('港交所')
        assert page.locator('.intel-item').count()==10
        assert any('market=HK' in url and 'security_id=HK%3AHKEX%3A02899' in url for url in requests)
        page.screenshot(path=str(OUT/'selected-security-market-identity.png'),full_page=True)

        page.locator('#symbol').fill('sample-no-record-for-pagination-zzz')
        page.wait_for_timeout(800)
        page.locator('#search-form').evaluate('(form)=>form.requestSubmit()')
        expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false',timeout=30000)
        expect(page.locator('#intel-status')).to_contain_text('没有找到本地相关记录')
        assert page.locator('.intel-item').count()==0
        assert page.locator('#intel-more').is_hidden()
        assert page.locator('#intel-more').evaluate('(element)=>getComputedStyle(element).display')=='none'
        assert any('query=sample-no-record-for-pagination-zzz&market=&source=all&scope=' in url for url in requests)
        page.screenshot(path=str(OUT/'empty-no-more-button.png'),full_page=True)
        assert not errors,errors
        browser.close()
    result={'passed':True,'source_filter_hidden':True,'selected_security_market_filter_hidden':True,
            'selected_security':'HK:HKEX:02899','selected_rows':10,'empty_search_rows':0,
            'load_more_hidden':True,'global_search_clears_prior_security_filters':True,
            'fetch_cache_hit':bool(fetches and fetches[-1].get('cache_hit')),'page_errors':errors,
            'requests':requests,'screenshots':[str(OUT/'selected-security-market-identity.png'),
                                               str(OUT/'empty-no-more-button.png')]}
    (OUT/'browser-results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=True,indent=2))


if __name__=='__main__':run()
