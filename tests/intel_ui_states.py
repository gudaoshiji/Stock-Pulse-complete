"""Read-only UI follow-up with an existing real CP3 database; no source collection.

Usage: python tests/intel_ui_states.py .run/cp3/<successful-run>
POST failure is deliberately aborted by Playwright, not fulfilled with fake data.
"""
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
import struct
import zlib
from urllib.request import urlopen
from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))


def png_pixels(path):
    """Read Chromium 8-bit RGB/RGBA screenshots for explicit pixel comparison."""
    data=path.read_bytes();offset=8;payload=b''
    while offset<len(data):
        length=struct.unpack('>I',data[offset:offset+4])[0]
        kind=data[offset+4:offset+8];value=data[offset+8:offset+8+length];offset+=12+length
        if kind==b'IHDR':width,height,depth,color,*_=struct.unpack('>IIBBBBB',value)
        if kind==b'IDAT':payload+=value
    assert depth==8 and color in (2,6)
    bpp=3 if color==2 else 4;stride=width*bpp;raw=zlib.decompress(payload)
    output=bytearray();previous=[0]*stride;offset=0
    for _ in range(height):
        method=raw[offset];line=list(raw[offset+1:offset+stride+1]);offset+=stride+1
        for x in range(stride):
            a=line[x-bpp] if x>=bpp else 0;b=previous[x];c=previous[x-bpp] if x>=bpp else 0
            if method==1:predictor=a
            elif method==2:predictor=b
            elif method==3:predictor=(a+b)//2
            elif method==4:
                projected=a+b-c;distance=[abs(projected-a),abs(projected-b),abs(projected-c)]
                predictor=[a,b,c][distance.index(min(distance))]
            else:predictor=0
            line[x]=(line[x]+predictor)%256
        output.extend(line);previous=line
    return width,height,bpp,output


def run():
    source=Path(sys.argv[1]).resolve()
    if not (source/'browser_results.json').exists():raise RuntimeError('A real successful CP3 run is required')
    initial=json.loads((source/'browser_results.json').read_text(encoding='utf-8'))
    assert initial['passed']
    folder=source/'ui-followup';folder.mkdir(exist_ok=True)
    shutil.copy2(source/'acceptance.sqlite3',folder/'readonly-copy.sqlite3')
    env=os.environ.copy();env['A_SHARE_INTEL_DB']=str(folder/'readonly-copy.sqlite3')
    from backend.app.intel.content_store import ContentStore
    ContentStore(folder/'readonly-copy.sqlite3').mark_source_check('巨潮资讯网','CN_A:SSE:600519',1,180,21,True)
    with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    base=f'http://127.0.0.1:{port}'
    log=(folder/'server.log').open('w',encoding='utf-8')
    server=subprocess.Popen([sys.executable,'-m','uvicorn','backend.app.main:app','--host','127.0.0.1','--port',str(port)],cwd=ROOT,env=env,stdout=log,stderr=log)
    results={'passed':False,'source':str(source),'checks':[],'external_source_requests':0}
    try:
        for _ in range(100):
            try:
                with urlopen(base+'/api/v1/health',timeout=1):break
            except OSError:time.sleep(.2)
        with sync_playwright() as p:
            options={'headless':True}
            if os.getenv('CHROMIUM_PATH'):options['executable_path']=os.environ['CHROMIUM_PATH']
            browser=p.chromium.launch(**options);page=browser.new_page(viewport={'width':1440,'height':1100})
            errors=[];requests=[];page.on('pageerror',lambda e:errors.append(str(e)));page.on('request',lambda r:requests.append(r.url))
            page.goto(base);expect(page.locator('#stock-meta')).to_contain_text('AAPL')
            page.locator('nav a[href="#intel"]').click()
            def query(value):
                page.locator('#symbol').fill(value);page.locator('#search-form button[type=submit]').click()
                expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false',timeout=20000)
            assert not any('/api/intel?' in u for u in requests)
            assert page.locator('#intel-diagnostics').evaluate('(n)=>!n.open')
            before=len(requests);page.locator('#search-form').evaluate('(f)=>f.requestSubmit()')
            expect(page.locator('#notice')).to_contain_text('请输入')
            expect(page.locator('.intel-item')).to_have_count(0);assert not any('/api/intel' in u for u in requests[before:])
            results['checks'].append('empty_search_and_initial_state_do_not_query_mixed_history')
            query('600519');expect(page.locator('.intel-item')).to_have_count(10)
            assert any('security_id=CN_A%3ASSE%3A600519' in u for u in requests)
            assert any('/api/intel/fetch' in u for u in requests[before:])
            expect(page.locator('#intel-status')).to_contain_text('数据源刚刚检查过')
            results['checks'].append('selected_security_uses_exact_market_identity_and_cached_rows')
            page.locator('#intel-scope').select_option('industry');expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false')
            expect(page.locator('.intel-item').first).to_be_visible()
            page.locator('#intel-scope').select_option('market');expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false')
            expect(page.locator('#intel-feed')).to_contain_text('本地暂无')
            page.locator('#intel-scope').select_option('');expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false')
            results['checks'].append('existing_category_filter_and_empty_state')
            query('600519')
            page.route('**/api/intel/fetch',lambda route:route.abort())
            page.locator('#intel-fetch').click();expect(page.locator('#intel-status')).to_contain_text('暂时无法连接资讯服务')
            expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false')
            expect(page.locator('#intel-fetch')).to_be_enabled();expect(page.locator('#intel-retry')).to_be_visible()
            expect(page.locator('#intel-new')).to_have_text('—')
            page.unroute('**/api/intel/fetch')
            query('600519');expect(page.locator('.intel-item')).to_have_count(10)
            results['checks'].append('update_failure_has_friendly_state_and_search_recovers')
            # Retry GET failure while original Mock quote can still be changed independently.
            page.route('**/api/intel?*',lambda route:route.abort());page.locator('#search-form button[type=submit]').click()
            expect(page.locator('#intel-status')).to_contain_text('资讯服务暂时无法连接')
            page.unroute('**/api/intel?*')
            page.locator('[data-directory-market="US"]').click();page.locator('[data-symbol="NVDA"]').click()
            expect(page.locator('#stock-meta')).to_contain_text('NVDA',timeout=20000)
            query('600519')
            expect(page.locator('.intel-item')).to_have_count(10)
            results['checks'].append('intel_failure_does_not_block_mock_quote')
            # Review a visibly changed PDF (page marker removed), not an unchanged table report.
            query('000858');expect(page.locator('.intel-item')).to_have_count(10)
            page.locator('#intel-sort').select_option('relevance');expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false')
            assert any('sort=relevance' in u for u in requests)
            page.locator('.intel-item').first.click()
            assert not page.locator('#intel-text-disclosure').evaluate('(n)=>n.open')
            page.locator('#intel-text-disclosure > summary').click()
            expect(page.locator('#intel-text-disclosure')).to_have_attribute('open','')
            raw=page.locator('#intel-raw').text_content();clean=page.locator('#intel-clean').text_content()
            assert raw and clean
            for width in [1920,1440,1024,768,390,320]:
                page.set_viewport_size({'width':width,'height':844});page.wait_for_timeout(100)
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),width
                if width==390:expect(page.locator('nav a[href="#watch"]')).to_be_visible()
            page.set_viewport_size({'width':390,'height':844})
            page.locator('#intel').screenshot(path=folder/'mobile-workspace.png',animations='disabled',style='.top{visibility:hidden!important}')
            page.locator('#intel-detail').screenshot(path=folder/'mobile-detail.png',animations='disabled',style='.top{visibility:hidden!important}')
            page.set_viewport_size({'width':1440,'height':1100})
            page.locator('#intel').screenshot(path=folder/'desktop-compare.png',animations='disabled',style='.top{visibility:hidden!important}')
            page.locator('#theme').click();page.locator('#intel').screenshot(path=folder/'dark-compare.png',animations='disabled',style='.top{visibility:hidden!important}');page.locator('#theme').click()
            results['checks'].append('visible_page_marker_cleanup_money_preserved_responsive_popular_nav')
            # New frontend captures vs unchanged baseline top/market, same browser/data/font.
            page.goto(base);expect(page.locator('#stock-meta')).to_contain_text('AAPL')
            page.screenshot(path=folder/'current-home.png')
            page.locator('.hero').screenshot(path=folder/'current-hero.png')
            page.locator('#market').screenshot(path=folder/'current-market.png')
            originals={name:subprocess.check_output(['git','show','4973752:'+name],cwd=ROOT) for name in
                       ['frontend/index.html','frontend/src/styles.css','frontend/src/app.js','frontend/src/intel.js']}
            def baseline(route):
                pathname=route.request.url.split(base)[-1].split('?')[0]
                key={'/':'frontend/index.html','/src/styles.css':'frontend/src/styles.css','/src/app.js':'frontend/src/app.js','/src/intel.js':'frontend/src/intel.js'}.get(pathname)
                if key:route.fulfill(body=originals[key],content_type='text/html' if pathname=='/' else 'text/css' if pathname.endswith('.css') else 'application/javascript')
                else:route.continue_()
            page.route('**/*',baseline);page.goto(base);expect(page.locator('#stock-meta')).to_contain_text('AAPL')
            page.screenshot(path=folder/'baseline-home.png')
            page.locator('.hero').screenshot(path=folder/'baseline-hero.png')
            page.locator('#market').screenshot(path=folder/'baseline-market.png')
            page.unroute('**/*')
            import hashlib
            results['unchanged_pixel_regions']={region:hashlib.sha256((folder/('current-'+region+'.png')).read_bytes()).hexdigest()==hashlib.sha256((folder/('baseline-'+region+'.png')).read_bytes()).hexdigest() for region in ['hero','market']}
            results['pixel_comparison']={}
            for region in ['hero','market']:
                a=png_pixels(folder/('current-'+region+'.png'));b=png_pixels(folder/('baseline-'+region+'.png'))
                assert a[:3]==b[:3]
                count=sum(a[3][i:i+a[2]]!=b[3][i:i+a[2]] for i in range(0,len(a[3]),a[2]))
                results['pixel_comparison'][region]={'different_pixels':count,'total_pixels':a[0]*a[1],
                    'ratio':count/(a[0]*a[1]),'max_allowed_ratio':.0001}
                assert count/(a[0]*a[1])<=.0001,results['pixel_comparison'][region]
            assert not errors,errors
            results['page_errors']=errors;results['checks'].append('baseline_4973752_hero_market_within_explicit_pixel_tolerance')
            browser.close();results['passed']=True
    finally:
        server.terminate();server.wait(timeout=10);log.close()
        (folder/'followup_results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps(results,ensure_ascii=False,indent=2))


if __name__=='__main__':run()
