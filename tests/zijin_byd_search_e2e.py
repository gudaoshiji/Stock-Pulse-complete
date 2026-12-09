"""Real CNINFO A/H security-search and selected-H-share browser regression."""
import json
import os
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parents[1]
BASE=os.getenv('STOCK_PULSE_URL','http://127.0.0.1:8000').rstrip('/')
OUT=ROOT/'.run'/'ah-security-search'
OUT.mkdir(parents=True,exist_ok=True)


def run():
    checks=[];errors=[];searches=[];fetches=[]
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        page=browser.new_page(viewport={'width':1440,'height':1000})
        page.on('pageerror',lambda error:errors.append(str(error)))
        def capture(response):
            if '/api/intel/securities/search' in response.url and response.status==200:
                searches.append({'query':response.request.post_data_json.get('query'),
                                 'market':response.request.post_data_json.get('market',''),
                                 'items':response.json().get('items',[])})
            if response.url.endswith('/api/intel/fetch') and response.status==200:
                fetches.append(response.json())
        page.on('response',capture)
        page.goto(BASE,wait_until='domcontentloaded')

        def suggestions(query, expected):
            page.locator('#symbol').fill(query)
            expect(page.locator('#suggestions .suggestion-option').first).to_be_visible(timeout=30000)
            texts=page.locator('#suggestions .suggestion-option').all_inner_texts()
            combined='\n'.join(texts)
            for value in expected: assert value in combined,(query,value,texts)
            return texts

        simplified=suggestions('紫金矿业',['601899','02899','上交所','港交所'])
        traditional=suggestions('紫金礦業',['601899','02899','上交所','港交所'])
        padded=suggestions('02899',['02899','港交所'])
        short=suggestions('2899',['002899','02899','深交所','港交所'])
        qualified=suggestions('02899.HK',['02899','港交所'])
        checks.append('five_requested_zijin_queries_resolve_to_source_backed_candidates')

        byd=suggestions('比亚迪',['002594','01211','深交所','港交所'])
        assert '00285' not in '\n'.join(byd),'unrelated BYD Electronics must not enter the BYD issuer match'
        checks.append('byd_exact_issuer_search_keeps_both_a_and_h_lines')

        # Select the real HK candidate through the visible UI. This uses the live
        # CNINFO adapter, then confirms the stored/API result has the exact HK identity.
        page.locator('#symbol').fill('02899.HK')
        candidate=page.locator('#suggestions .suggestion-option').filter(has_text='02899').filter(has_text='港交所').first
        expect(candidate).to_be_visible(timeout=30000)
        candidate.click()
        expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false',timeout=240000)
        expect(page.locator('#intel-scope')).to_have_value('stock')
        expect(page.locator('#intel-market')).to_have_value('HK')
        expect(page.locator('#intel-count')).to_contain_text('02899')
        if page.locator('.intel-item').count():
            expect(page.locator('.intel-item').first).to_contain_text('02899')
        final=page.request.get(BASE+'/api/intel?scope=stock&security_id=HK%3AHKEX%3A02899&market=HK')
        assert final.status==200
        data=final.json()
        assert all(item['security_id']=='HK:HKEX:02899' for item in data['items'])
        assert data['total']>0
        page.screenshot(path=str(OUT/'zijin-hk-results.png'),full_page=True)
        checks.append('visible_selection_fetches_and_displays_zijin_hk_only')

        # Change the type filter, then select BYD HK from its issuer suggestions.
        # Selection must reset to all stock-linked information for the new security.
        page.locator('#intel-scope').select_option('industry')
        page.locator('#symbol').fill('比亚迪')
        candidate=page.locator('#suggestions .suggestion-option').filter(has_text='01211').filter(has_text='港交所').first
        expect(candidate).to_be_visible(timeout=30000)
        candidate.click()
        expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false',timeout=240000)
        expect(page.locator('#intel-scope')).to_have_value('stock')
        expect(page.locator('#intel-market')).to_have_value('HK')
        if page.locator('.intel-item').count():
            expect(page.locator('.intel-item').first).to_contain_text('01211')
        byd_result=page.request.get(BASE+'/api/intel?scope=stock&security_id=HK%3AHKEX%3A01211&market=HK')
        assert byd_result.status==200 and byd_result.json()['total']>0
        assert all(item['security_id']=='HK:HKEX:01211' for item in byd_result.json()['items'])
        page.screenshot(path=str(OUT/'byd-hk-filter-reset.png'),full_page=True)
        checks.append('switching_security_resets_stale_information_type_filter')
        assert not errors,errors
        browser.close()

    result={'passed':True,'base':BASE,'checks':checks,'search_queries':[x['query'] for x in searches],
            'candidate_security_ids':{x['query']:[i['security_id'] for i in x['items']] for x in searches},
            'fetch_results':[{'query':x.get('query'),'stock_code':x.get('stock_code'),'market':x.get('market'),
                              'security_id':x.get('security_id'),'total':x.get('total'),'source_total':x.get('source_total'),
                              'new':x.get('new'),'duplicate':x.get('duplicate'),'failed':x.get('failed'),
                              'cache_hit':x.get('cache_hit')} for x in fetches],
            'page_errors':errors,'screenshots':[str(OUT/'zijin-hk-results.png'),str(OUT/'byd-hk-filter-reset.png')]}
    (OUT/'results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=True,indent=2))


if __name__=='__main__':run()
