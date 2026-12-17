"""Run with a local uvicorn instance and dedicated test databases. Uses external providers."""
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

base = sys.argv[1] if len(sys.argv)>1 else 'http://127.0.0.1:8000'
out = Path('.run/dashboard-tests')
out.mkdir(parents=True,exist_ok=True)
with sync_playwright() as pw:
    browser = pw.chromium.launch()
    page = browser.new_page(viewport={"width":1440,"height":1050},timezone_id="America/New_York")
    loc = page.locator
    errors, network, console = [], [], []
    page.on('pageerror',lambda e: errors.append(str(e)))
    page.on('console',lambda m: console.append(m.text) if m.type in ['error','warning'] else None)
    page.on('response',lambda r: network.append((r.status,r.url.split('?')[0])))
    page.on('requestfailed',lambda r: print('request failed:',r.url.split('?')[0],r.failure))
    page.goto(base.rstrip('/')+'/#market')
    expect(loc('#daily-price')).not_to_have_text('—',timeout=20000)
    with page.expect_response(lambda r:'/api/v1/market/600519/daily?refresh=true' in r.url):
        loc('#daily-refresh').click()
    expect(loc('#daily-source')).to_contain_text('已连接腾讯证券')
    expect(loc('#daily-refresh')).to_be_enabled()
    loc('[data-chart-mode="relative"]').click()
    expect(loc('#relative-summary')).to_contain_text('个股区间收益',timeout=15000)
    expect(loc('#relative-summary')).to_contain_text('沪深300同期收益')
    expect(loc('#relative-canvas canvas').first).to_be_visible()
    assert any(p['stock_pct']==0 and p['index_pct']==0 for p in page.evaluate("fetch('/api/v1/market/600519/comparison?sessions=5').then(r=>r.json()).then(x=>x.points)"))
    loc('[data-days="65"]').click()
    expect(loc('#relative-summary')).to_contain_text('近3月')
    loc('[data-chart-mode="ohlc"]').click()
    expect(loc('.day-event').first).to_be_visible(timeout=240000)
    expect(loc('#intel-workspace')).to_have_attribute('aria-busy','false',timeout=240000)
    assert loc('#daily-canvas canvas').count()>=6
    assert loc('#event-feed').evaluate("el=>el.clientHeight>80")
    assert abs(loc('.daily-plot').bounding_box()['height']-loc('.day-events').bounding_box()['height'])<260
    loc('#market').screenshot(path=out/'dashboard.png')
    for period in ['week','month','day']:
        loc('#period').select_option(period)
        if period!='day':
            expect(loc('#period-note')).to_contain_text('汇总',timeout=15000)
        else:
            expect(loc('#period-note')).to_be_hidden()
    with page.expect_download() as download:
        loc('#export-bars').click()
    body=download.value.path().read_text(encoding='utf-8-sig')
    assert 'CN_A:SSE:600519,day,unadjusted' in body and len(body.splitlines())>=251
    if loc('#full-chart').is_visible():
        loc('#full-chart').click()
        page.wait_for_function('!!document.fullscreenElement',timeout=5000)
        loc('#full-chart').click()
        page.wait_for_function('!document.fullscreenElement')
    first=loc('.day-event').filter(has_text='中期权益分派实施公告').first
    event_date=first.get_attribute('data-date')
    assert event_date=='2026-12-14'
    first.click()
    expect(loc('#side-title')).to_have_text('事件复盘')
    expect(loc('#event-overlay .selection-label')).to_contain_text('2026-12-14')
    expect(loc('#event-feed')).to_contain_text('每股现金红利25.60元')
    expect(loc('#event-feed')).to_contain_text('T+3')
    expect(loc('#event-feed')).to_contain_text('-1.81%')
    expect(loc('#event-feed')).to_contain_text('-1.66 pp')
    expect(loc('#daily-readout')).to_contain_text('2026-12-14')
    expect(loc('#intel-detail h3')).to_have_text(loc('.intel-item').first.locator('strong').inner_text())
    loc('#show-all').click()
    loc('[data-days="245"]').click()
    spikes=page.evaluate("fetch('/api/v1/market/600519/daily').then(r=>r.json()).then(d=>d.bars.filter(b=>b.volume_spike).slice(-40).map(b=>b.date))")
    assert spikes, 'No observed abnormal-volume days in recent history'
    target=spikes[-1];box=loc('#daily-canvas').bounding_box();lo,hi=70,box['width']-85
    import re
    for _ in range(14):
        x=(lo+hi)/2;loc('#daily-canvas').hover(position={'x':x,'y':100});page.wait_for_timeout(80)
        hovered=re.findall(r'202[0-9]-[0-9]{2}-[0-9]{2}',loc('#daily-readout').inner_text())[-1]
        if hovered<target:lo=x+1
        else:hi=x-1
    x=max(70,min(box['width']-85,(lo+hi)/2))
    for probe in [x+d for step in range(1,24) for d in (-step,step) if 70<x+d<box['width']-85]:
        loc('#daily-canvas').hover(position={'x':probe,'y':100});page.wait_for_timeout(40)
        hovered=re.findall(r'202[0-9]-[0-9]{2}-[0-9]{2}',loc('#daily-readout').inner_text())[-1]
        if hovered==target:x=probe;break
    loc('#daily-canvas').click(position={'x':x,'y':100})
    expect(loc('#daily-readout')).to_contain_text(target)
    expect(loc('#side-title')).to_have_text('异常放量复盘')
    expect(loc('#event-feed')).to_contain_text('此前20日均量')
    expect(loc('#event-feed')).to_contain_text('沪深300当日')
    loc('#show-all').click()
    for layer in ['ma','boll','events','spikes','rsi']:
        loc(f'[data-layer="{layer}"]').click()
    expect(loc('#daily-readout')).to_contain_text('RSI14')
    expect(loc('#daily-readout')).to_contain_text('上轨')
    expect(loc('#daily-readout')).not_to_contain_text('MA60')
    for layer in ['ma','boll','events','spikes','macd']:
        loc(f'[data-layer="{layer}"]').click()
    loc('[data-days="245"]').click()
    loc('[data-chart-mode="relative"]').click()
    expect(loc('#relative-summary')).to_be_visible()
    loc('[data-days="125"]').click()
    expect(loc('#relative-summary')).to_contain_text('半年')
    loc('[data-chart-mode="ohlc"]').click()
    area=loc('#daily-canvas')
    def date_at(x):
        area.hover(position={'x':x,'y':110})
        page.wait_for_timeout(250)
        import re
        return re.findall(r'202[0-9]-[0-9]{2}-[0-9]{2}',loc('#daily-readout').inner_text())[-1]
    date1=date_at(200)
    date_at(460)
    page.mouse.wheel(0,-340)
    page.wait_for_timeout(400)
    date2=date_at(200)
    assert date1!=date2,(date1,date2)
    area.click(position={'x':200,'y':110})
    expect(loc('#selected-day')).to_contain_text(date2)
    box=area.bounding_box()
    page.mouse.move(box['x']+220,box['y']+70)
    page.mouse.down()
    page.mouse.move(box['x']+390,box['y']+70,steps=12)
    page.mouse.up()
    assert date_at(200)!=date2
    loc('#show-all').click()
    loc('#intel-sort').select_option('relevance')
    expect(loc('#intel-workspace')).to_have_attribute('aria-busy','false')
    loc('.intel-item').nth(1).click()
    expect(loc('#selected-day')).to_contain_text('交易日')
    loc('#intel-text-disclosure summary').first.click()
    assert loc('#intel-raw').inner_text() and loc('#intel-clean').inner_text()
    loc('#theme').click()
    loc('#daily-colors').click()
    expect(loc('#daily-colors')).to_have_text('绿涨红跌')
    loc('#save-stock').click()
    loc('[data-directory-market="saved"]').click()
    expect(loc('[data-symbol="600519"]')).to_have_attribute('aria-pressed','true')
    loc('[data-directory-market="CN"]').click()
    loc('[data-symbol="000001"]').click()
    expect(loc('#daily-name')).to_have_text('平安银行')
    expect(loc('#intel-count')).to_contain_text('000001')
    expect(loc('#event-feed')).not_to_contain_text('贵州茅台')
    def search(q):
        loc('#symbol').fill(q)
        loc('#symbol').press('Enter')
    search('五粮液')
    page.wait_for_function("""() => document.querySelector('#daily-code').textContent.includes('000858') ||
        !!document.querySelector('#suggestions:not([hidden]) button')""",timeout=30000)
    if '000858' not in loc('#daily-code').inner_text():
        loc('.suggestion-option').filter(has_text='000858').first.click()
    expect(loc('#daily-code')).to_contain_text('000858')
    expect(loc('#daily-source')).to_contain_text('腾讯证券',timeout=15000)
    expect(loc('#intel-workspace')).to_have_attribute('aria-busy','false',timeout=240000)
    expect(loc('#intel-count')).to_contain_text('000858')
    expect(loc('.day-event').first).to_be_visible()
    print('Live non-catalog:',loc('#daily-name').inner_text(),loc('#intel-count').inner_text(),flush=True)
    for width in [1920,1366,1024,768,390,360]:
        page.set_viewport_size({'width':width,'height':844})
        page.wait_for_timeout(300)
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'), width
        if width==390:
            page.evaluate("window.scrollTo({top:0,behavior:'instant'})")
            page.wait_for_timeout(200)
            loc('#market').screenshot(path=out/'mobile.png')
    bad=[r for r in network if r[0]>=400]
    print('live HTTP responses',len(network),'errors',bad,console,errors,flush=True)
    assert not errors and not bad and not console
    # Deliberately synthesize only the failure, never the displayed price or disclosures.
    page.route('**/market/600519/daily*',lambda route:route.fulfill(status=503,json={'detail':'模拟上游故障'}))
    search('600519')
    expect(loc('#daily-source')).to_contain_text('模拟上游故障')
    expect(loc('#daily-price')).to_have_text('—')
    assert not loc('#daily-panel').is_visible()
    page.unroute('**/market/600519/daily*')
    loc('#daily-refresh').click()
    expect(loc('#daily-source')).to_contain_text('腾讯证券',timeout=20000)
    search('688981')
    search('300750')
    search('600519')
    expect(loc('#daily-name')).to_have_text('贵州茅台',timeout=15000)
    expect(loc('#intel-count')).to_contain_text('600519')
    expect(loc('#intel-workspace')).to_have_attribute('aria-busy','false',timeout=240000)
    expect(loc('.day-event').first).to_contain_text('茅台')
    assert not errors,errors
    print('PASS chart interaction, event alignment, watchlist, mobile, simulated 503 and rapid switches')
    browser.close()
