"""Real-mode regression for directory bootstrap and isolated quote failures."""
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright, expect

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
OUT = Path(".run/final-acceptance/watchlist.png")
OUT.parent.mkdir(parents=True, exist_ok=True)

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1440, "height": 1000})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.route("**/api/v1/config", lambda route: route.fulfill(status=503, body="config unavailable"))

    start = time.perf_counter()
    page.goto(BASE.rstrip("/") + "/#market")
    page.locator("#watch").scroll_into_view_if_needed()
    expect(page.locator("#watchlist .watch")).to_have_count(9, timeout=3000)
    expect(page.locator("#watchlist .watch strong").first).to_have_text("贵州茅台")
    list_ms = round((time.perf_counter() - start) * 1000)
    expect(page.locator("#daily-price")).not_to_have_text("—", timeout=30000)

    page.route("**/api/v1/market/300750/daily*", lambda route: route.fulfill(status=503, json={"detail": "上游不可用"}))
    page.locator("#directory-reload").click()
    expect(page.locator('.watch[data-symbol="300750"] .watch-status')).to_contain_text("暂不可用", timeout=12000)
    for code in ("600519", "002594", "600036"):
        expect(page.locator(f'.watch[data-symbol="{code}"] .watch-price')).not_to_have_text("—", timeout=12000)
    assert "Mock" not in page.locator("#watch").inner_text()

    page.unroute("**/api/v1/market/300750/daily*")
    page.locator("#directory-reload").click()
    for code in ("600519", "300750", "002594", "600036", "000858", "601318", "688981", "300059", "000001"):
        expect(page.locator(f'.watch[data-symbol="{code}"] .watch-status')).not_to_contain_text("正在读取", timeout=20000)
    expect(page.locator('.watch[data-symbol="300750"] .watch-price')).not_to_have_text("—", timeout=12000)
    page.locator("#watch").screenshot(path=OUT)
    assert not errors, errors
    print(f"WATCHLIST PASS: identities in {list_ms} ms, isolated 503 and retry recovered, page errors={errors}")
    browser.close()
