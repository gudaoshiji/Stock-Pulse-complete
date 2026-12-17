"""Run against an explicit test server: MARKET_MODE=test python tests/e2e.py [http://127.0.0.1:8000]."""
import os, sys
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

url=sys.argv[1] if len(sys.argv)>1 else 'http://127.0.0.1:8000'
with sync_playwright() as p:
    options={'headless':True}
    if os.getenv('CHROMIUM_PATH'): options['executable_path']=os.environ['CHROMIUM_PATH']
    browser=p.chromium.launch(**options)
    page=browser.new_page(viewport={'width':1440,'height':1050})
    errors=[]; successful=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.on('response',lambda r:successful.append(r.url) if '/api/v1/' in r.url and r.status==200 else None)
    page.goto(url.rstrip('/')+'/demo?demo=1')
    expect(page.locator('#stock-meta')).to_contain_text('AAPL',timeout=15000)
    original=page.locator('#price').inner_text()
    page.locator('#symbol').fill('nvda');page.locator('#symbol').press('Enter')
    expect(page.locator('#stock-meta')).to_contain_text('NVDA')
    assert page.locator('#price').inner_text()!=original
    page.locator('[data-range="1Y"]').click();expect(page.locator('[data-range="1Y"]')).to_have_attribute('aria-pressed','true')
    page.locator('[data-mode="candle"]').click();expect(page.locator('[data-mode="candle"]')).to_have_attribute('aria-pressed','true')
    assert page.locator('#chart svg rect').count()>=500
    page.locator('#zoom-in').click();assert page.locator('#chart svg rect').count()<500
    page.locator('#reset').click();assert page.locator('#chart svg rect').count()>=500
    page.locator('#chart').hover(position={'x':200,'y':100});expect(page.locator('#readout')).to_contain_text('收')
    page.locator('#colors').click();expect(page.locator('#color-label')).to_have_text('绿涨红跌')
    page.locator('#theme').click();expect(page.locator('body')).to_have_class('reverse dark');page.locator('#theme').click()
    page.locator('#symbol').fill('不存在的资讯关键词abcdef');expect(page.locator('#search-form button[type=submit]')).to_be_enabled()
    with page.expect_response(lambda r:'/api/intel?query=' in r.url,timeout=20000):page.locator('#search-form button[type=submit]').click()
    expect(page.locator('#intel-workspace')).to_have_attribute('aria-busy','false')
    expect(page.locator('#intel-status')).to_contain_text('没有找到本地相关记录');expect(page.locator('#stock-meta')).to_contain_text('NVDA')
    page.locator('#symbol').fill('');page.locator('#symbol').press('Enter');expect(page.locator('#notice')).to_contain_text('请输入')
    prior_fetches=page.evaluate("performance.getEntriesByType('resource').filter(x=>x.name.includes('/api/intel/fetch')).length");page.locator('#symbol').fill('苹果');expect(page.locator('#suggestions')).to_contain_text('AAPL');page.locator('#suggestions button').first.click();expect(page.locator('#stock-meta')).to_contain_text('AAPL');expect(page.locator('#intel-status')).to_contain_text('Mock 行情样本');assert page.evaluate("performance.getEntriesByType('resource').filter(x=>x.name.includes('/api/intel/fetch')).length")==prior_fetches
    page.locator('[data-directory-market="US"]').click();page.route('**/api/v1/stocks/TSLA/quote',lambda r:r.abort());page.locator('[data-symbol="TSLA"]').click();expect(page.locator('#market-notice')).to_contain_text('无法连接');expect(page.locator('#stock-meta')).to_contain_text('AAPL');page.unroute('**/api/v1/stocks/TSLA/quote');page.locator('#market-notice').get_by_role('button',name='重试').click();expect(page.locator('#stock-meta')).to_contain_text('TSLA')
    page.locator('[data-symbol="AAPL"]').click();expect(page.locator('#stock-meta')).to_contain_text('AAPL');page.locator('[data-range="1D"]').click();expect(page.locator('[data-range="1D"]')).to_have_attribute('aria-pressed','true');page.locator('[data-mode="area"]').click();page.locator('#colors').click();page.locator('#chart').hover(position={'x':300,'y':120});page.locator('h1').hover()
    assert any('/quote' in u for u in successful) and any('/history' in u for u in successful)
    if os.getenv('SCREENSHOT_DIR'):
        dest=Path(os.environ['SCREENSHOT_DIR']);dest.mkdir(parents=True,exist_ok=True);page.screenshot(path=dest/'desktop.png',full_page=True)
    for width in [1920,1440,1366,1024,768,390]:
        page.set_viewport_size({'width':width,'height':844});page.wait_for_timeout(200);assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), width
    if os.getenv('SCREENSHOT_DIR'):page.screenshot(path=dest/'mobile.png',full_page=True)
    assert not errors, errors
    print('E2E PASS: query, actual API calls, history, candles, zoom/reset, hover, colors, invalid/empty input, search, failure/retry, mobile layout; no uncaught JS exceptions.')
    browser.close()
