"""Run against a live server: python tests/e2e.py [http://127.0.0.1:8000]."""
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
    page.add_init_script("localStorage.setItem('pulse-data', 'mock')")
    page.goto(url)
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
    page.locator('#symbol').fill('ZZZZ');page.locator('#symbol').press('Enter');expect(page.locator('#notice')).to_contain_text('暂不支持');expect(page.locator('#stock-meta')).to_contain_text('NVDA')
    page.locator('#symbol').fill('');page.locator('#symbol').press('Enter');expect(page.locator('#notice')).to_contain_text('请输入')
    page.locator('#symbol').fill('苹果');expect(page.locator('#suggestions')).to_contain_text('AAPL');page.locator('#suggestions button').first.click();expect(page.locator('#stock-meta')).to_contain_text('AAPL')
    page.route('**/api/v1/stocks/TSLA/quote*',lambda r:r.abort());page.locator('[data-symbol="TSLA"]').click();expect(page.locator('#market-notice')).to_contain_text('无法连接');expect(page.locator('#stock-meta')).to_contain_text('AAPL');page.unroute('**/api/v1/stocks/TSLA/quote*');page.locator('#market-notice').get_by_role('button',name='重试').click();expect(page.locator('#stock-meta')).to_contain_text('TSLA')
    page.locator('[data-symbol="AAPL"]').click();expect(page.locator('#stock-meta')).to_contain_text('AAPL');page.locator('[data-range="1D"]').click();expect(page.locator('[data-range="1D"]')).to_have_attribute('aria-pressed','true');page.locator('[data-mode="area"]').click();page.locator('#colors').click();page.locator('#chart').hover(position={'x':300,'y':120});page.locator('h1').hover()
    assert any('/quote' in u for u in successful) and any('/history' in u for u in successful)
    if os.getenv('SCREENSHOT_DIR'):
        dest=Path(os.environ['SCREENSHOT_DIR']);dest.mkdir(parents=True,exist_ok=True);page.screenshot(path=dest/'desktop.png',full_page=True)
    for width in [1920,1440,1366,1024,768,390]:
        page.set_viewport_size({'width':width,'height':844});page.wait_for_timeout(200);assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), width
    page.route('**/api/v1/**mode=real*',lambda route:route.abort())
    page.locator('#source').click()
    expect(page.locator('#market-notice')).to_contain_text('无法连接')
    expect(page.locator('#source-label')).to_have_text('模拟行情')
    expect(page.locator('[data-range="1D"]')).to_be_disabled()
    expect(page.locator('#chart-period-hint')).to_contain_text('免费源无分时')
    page.unroute('**/api/v1/**mode=real*')
    page.locator('#source').click()
    expect(page.locator('#stock-meta')).to_contain_text('AAPL')
    expect(page.locator('#source-label')).to_have_text('模拟行情')
    expect(page.locator('[data-range="1D"]')).to_be_enabled()
    failed_page=browser.new_page(viewport={'width':1440,'height':900})
    failed_page.add_init_script("localStorage.setItem('pulse-data', 'mock')")
    failed_page.route('**/api/v1/stocks/AAPL/quote*',lambda route:route.abort())
    failed_page.goto(url)
    expect(failed_page.locator('#stock-name')).to_have_text('行情暂不可用')
    expect(failed_page.locator('#chart')).to_have_attribute('aria-busy','false')
    assert failed_page.locator('#stock-name').inner_text()!='正在加载行情'
    failed_page.close()
    real_failure_page=browser.new_page(viewport={'width':1440,'height':900})
    real_failure_page.route('**/api/v1/**mode=real*',lambda route:route.abort())
    real_failure_page.goto(url+'?data=real')
    expect(real_failure_page.locator('[data-range="1D"]')).to_be_disabled()
    expect(real_failure_page.locator('[data-range="5D"]')).to_have_attribute('aria-pressed','true')
    expect(real_failure_page.locator('#stock-name')).to_have_text('行情暂不可用')
    expect(real_failure_page.locator('#source-label')).to_have_text('真实行情')
    expect(real_failure_page.locator('#chart')).to_have_attribute('aria-busy','false')
    real_failure_page.close()
    if os.getenv('SCREENSHOT_DIR'):page.screenshot(path=dest/'mobile.png',full_page=True)
    assert not errors, errors
    print('E2E PASS: query, actual API calls, history, candles, zoom/reset, hover, colors, invalid/empty input, search, failure/retry, mobile layout; no uncaught JS exceptions.')
    browser.close()
