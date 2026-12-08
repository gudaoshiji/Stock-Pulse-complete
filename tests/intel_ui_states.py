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
            errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            page.goto(base);expect(page.locator('#stock-meta')).to_contain_text('AAPL')
            page.locator('nav a[href="#intel"]').click()
            def query(value):
                page.locator('#intel-query').fill(value);page.locator('#intel-search').click()
                expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false',timeout=20000)
                expect(page.locator('#intel-status')).to_contain_text('本地已采集信息总览' if not value else '本地搜索完成')
            assert page.locator('#intel-search').text_content()=='搜索'
            assert page.locator('#intel-fetch').text_content()=='实时获取'
            assert page.locator('#intel-refresh').count()==0
            query('');expect(page.locator('#intel-status')).to_contain_text('不代表全市场或实时信息');expect(page.locator('.intel-item')).to_have_count(20)
            expect(page.locator('#intel-more')).to_be_visible();page.locator('#intel-more').click()
            expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false')
            expect(page.locator('.intel-item')).to_have_count(22);expect(page.locator('#intel-more')).not_to_be_visible()
            ids=page.locator('.intel-item').evaluate_all('(nodes)=>nodes.map(n=>n.dataset.documentId)')
            assert len(set(ids))==22
            results['checks'].append('real_22_rows_pagination_no_duplicate_ids')
            page.locator('#intel-scope').select_option('industry');expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false')
            assert page.locator('.intel-item').count()>0
            expect(page.locator('.intel-item .intel-tag').first).to_contain_text('行业候选')
            page.locator('#intel-scope').select_option('market');expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false')
            expect(page.locator('#intel-feed')).to_contain_text('暂无匹配的本地已采集信息')
            page.locator('#intel-scope').select_option('');expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false')
            results['checks'].append('actual_industry_filter_and_empty_market_filter')
            query('600519')
            page.route('**/api/intel/fetch',lambda route:route.abort())
            page.locator('#intel-fetch').click();expect(page.locator('#intel-status')).to_contain_text('无法连接')
            expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false')
            expect(page.locator('#intel-fetch')).to_be_enabled();expect(page.locator('#intel-retry')).to_be_visible()
            expect(page.locator('#intel-new')).to_have_text('—')
            page.unroute('**/api/intel/fetch')
            query('600519');expect(page.locator('.intel-item')).to_have_count(10)
            results['checks'].append('fetch_network_failure_clears_stats_loading_and_query_recovers')
            # Retry GET failure while original Mock quote can still be changed independently.
            page.route('**/api/intel?*',lambda route:route.abort());page.locator('#intel-search').click()
            expect(page.locator('#intel-status')).to_contain_text('无法连接')
            page.locator('#symbol').fill('NVDA');page.locator('#symbol').press('Enter')
            expect(page.locator('#stock-meta')).to_contain_text('NVDA')
            page.unroute('**/api/intel?*');page.locator('#intel-retry').click()
            expect(page.locator('#intel-status')).to_contain_text('本地搜索完成')
            results['checks'].append('intel_failure_does_not_block_mock_quote')
            # Review a visibly changed PDF (page marker removed), not an unchanged table report.
            page.locator('#intel-sort').select_option('time');expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false')
            page.locator('.intel-item').filter(has_text='2026年中期利润分配方案公告').click()
            raw=page.locator('#intel-raw').text_content();clean=page.locator('#intel-clean').text_content()
            assert raw.startswith('1\n') and not clean.startswith('1\n')
            assert '25.60' in raw and '25.60' in clean and '保证' in clean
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
            originals={name:subprocess.check_output(['git','show','6394103:'+name],cwd=ROOT) for name in
                       ['frontend/index.html','frontend/src/styles.css','frontend/src/app.js']}
            def baseline(route):
                pathname=route.request.url.split(base)[-1].split('?')[0]
                key={'/':'frontend/index.html','/src/styles.css':'frontend/src/styles.css','/src/app.js':'frontend/src/app.js'}.get(pathname)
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
            results['page_errors']=errors;results['checks'].append('baseline_6394103_hero_market_within_explicit_pixel_tolerance')
            browser.close();results['passed']=True
    finally:
        server.terminate();server.wait(timeout=10);log.close()
        (folder/'followup_results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps(results,ensure_ascii=False,indent=2))


if __name__=='__main__':run()
