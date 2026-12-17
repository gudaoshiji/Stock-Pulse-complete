"""Browser checks for the production real-data mode."""
import sys
import re
from playwright.sync_api import sync_playwright, expect

BASE=sys.argv[1] if len(sys.argv)>1 else 'http://127.0.0.1:8000'
with sync_playwright() as p:
    browser=p.chromium.launch()
    page=browser.new_page(viewport={'width':1440,'height':1000})
    errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
    page.goto(BASE.rstrip('/')+'/#market')
    expect(page.locator('#daily-price')).to_have_text('1512.00',timeout=30000)
    body=page.locator('body').inner_text()
    assert 'Mock' not in body and '模拟' not in body
    expect(page.locator('#daily-source')).to_contain_text('真实',timeout=10000)
    expect(page.locator('#watchlist .watch').first).to_be_visible(timeout=20000)
    expect(page.locator('#watchlist .watch-status').first).to_contain_text(
        re.compile(r'· (?:真实日线|本地缓存|旧缓存)'),timeout=30000)
    assert not page.locator('[data-directory-market="HK"]').count()
    assert not page.locator('[data-directory-market="US"]').count()
    page.route('**/api/v1/market/600519/daily*',lambda route:route.fulfill(status=503,json={'detail':'上游不可用'}))
    page.locator('#daily-refresh').click()
    expect(page.locator('#daily-source')).to_contain_text('请求失败',timeout=10000)
    expect(page.locator('#daily-price')).to_have_text('—')
    assert 'Mock' not in page.locator('body').inner_text()
    assert not errors,errors
    print('REAL MODE PASS: real default, no Mock UI, real cards, hidden unsupported markets, no Mock fallback')
    browser.close()
