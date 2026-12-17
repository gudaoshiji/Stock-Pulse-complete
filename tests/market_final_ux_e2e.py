"""Browser regression for final third-assignment market interactions."""
import re
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
OUT = Path(".run/final-acceptance")
OUT.mkdir(parents=True, exist_ok=True)

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1600, "height": 1100}, timezone_id="Asia/Shanghai")
    errors, console_errors, assets = [], [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("console", lambda msg: console_errors.append(msg.text) if msg.type in ("error", "warning") else None)
    page.on("response", lambda response: assets.append((response.url, response.status, response.headers.get("cache-control")))
           if any(name in response.url for name in ("/src/app.js", "/src/dashboard.js", "/src/events.js", "/src/styles.css")) else None)

    response = page.goto(BASE.rstrip("/") + "/#market")
    assert response and response.headers.get("cache-control") == "no-cache, must-revalidate"
    expect(page.locator("#daily-name")).to_have_text("贵州茅台", timeout=20000)
    expect(page.locator("#daily-price")).to_have_text("1512.00", timeout=20000)
    page.screenshot(path=OUT / "final-latest-maotai.png")

    def search_security(code, name, close_text=None):
        field = page.locator("#symbol")
        field.fill(code)
        field.press("Enter")
        page.wait_for_function(
            "code => document.querySelector('#daily-code').textContent.includes(code) || "
            "!!document.querySelector('#suggestions:not([hidden]) button')",
            arg=code,
            timeout=20000,
        )
        if code not in page.locator("#daily-code").inner_text():
            page.locator(".suggestion-option").filter(has_text=code).first.click()
        expect(page.locator("#daily-code")).to_contain_text(code, timeout=15000)
        expect(page.locator("#daily-name")).to_have_text(name, timeout=15000)
        expect(page.locator("#daily-price")).not_to_have_text("—", timeout=15000)
        if close_text:
            expect(page.locator("#daily-price")).to_have_text(close_text)

    search_security("300750", "宁德时代", "206.73")
    expect(page.locator("#daily-price-label")).to_contain_text("2026-12-17")
    expect(page.locator("#return-latest")).to_be_hidden()
    page.screenshot(path=OUT / "final-latest-300750.png")

    # Week/month candles use their own aggregation. The quote header remains daily.
    daily = page.evaluate("fetch('/api/v1/market/300750/daily').then(r=>r.json())")
    for period in ("week", "month"):
        aggregate = page.evaluate(
            "period => fetch(`/api/v1/market/300750/daily?period=${period}`).then(r=>r.json())", period
        )
        assert aggregate["bars"][-1]["close"] == daily["bars"][-1]["close"] == 206.73
        assert aggregate["last_day"] == daily["last_day"] == "2026-12-17"
        page.locator("#period").select_option(period)
        expect(page.locator("#period-note")).to_contain_text("按", timeout=12000)
        expect(page.locator("#daily-price")).to_have_text("206.73")
        expect(page.locator("#daily-price-label")).to_contain_text("2026-12-17")
    page.locator("#period").select_option("day")
    expect(page.locator("#period-note")).to_be_hidden()

    page.locator("#period").select_option("week")
    page.locator('[data-days="245"]').click()
    page.locator('[data-layer="boll"]').click()
    chart_box = page.locator("#daily-canvas").bounding_box()
    page.mouse.move(chart_box["x"] + 420, chart_box["y"] + 140)
    page.mouse.down()
    page.mouse.move(chart_box["x"] + 620, chart_box["y"] + 140, steps=12)
    page.mouse.up()
    expect(page.locator("#return-latest")).to_be_visible(timeout=3000)
    page.locator("#return-latest").click()
    expect(page.locator("#return-latest")).to_be_hidden()
    expect(page.locator("#period")).to_have_value("week")
    expect(page.locator('[data-days="245"]')).to_have_attribute("aria-pressed", "true")
    expect(page.locator('[data-layer="boll"]')).to_have_attribute("aria-pressed", "true")
    page.locator('[data-layer="boll"]').click()
    page.locator("#period").select_option("day")
    page.locator('[data-days="125"]').click()

    def select_day(day, close):
        box = page.locator("#daily-canvas").bounding_box()
        low, high = 30, box["width"] - 90

        def hover_date(x):
            page.locator("#daily-canvas").hover(position={"x": x, "y": 100})
            page.wait_for_timeout(45)
            found = re.findall(r"202\d-\d\d-\d\d", page.locator("#daily-readout").inner_text())
            return found[-1] if found else ""

        for _ in range(14):
            x = (low + high) / 2
            day_at_x = hover_date(x)
            if day_at_x < day:
                low = x + 1
            else:
                high = x - 1
        hit = next((x for x in range(round(x) - 32, round(x) + 33)
                    if 35 < x < box["width"] - 95 and hover_date(x) == day), None)
        assert hit is not None, f"{day} is not in the visible K-line range"
        page.locator("#daily-canvas").click(position={"x": hit, "y": 100})
        expect(page.locator("#daily-readout")).to_contain_text(f"复盘选中交易日 {day}")
        expect(page.locator("#daily-readout")).to_contain_text(close)
        expect(page.locator("#return-latest")).to_be_visible()

    select_day("2026-12-01", "220.00")
    page.screenshot(path=OUT / "final-history-review.png")
    page.locator("#return-latest").click()
    expect(page.locator("#return-latest")).to_be_hidden()
    expect(page.locator("#side-title")).to_have_text("公司公告")
    expect(page.locator("#daily-price")).to_have_text("206.73")
    assert "复盘选中交易日" not in page.locator("#daily-readout").inner_text()

    select_day("2026-10-22", "220.41")
    expect(page.locator("#event-feed")).to_contain_text("放量下跌。", timeout=15000)
    expect(page.locator("#event-feed")).to_contain_text("2.04 倍")
    expect(page.locator("#event-feed")).to_contain_text("下跌3.29%")
    expect(page.locator("#event-feed")).to_contain_text("跑输沪深300 1.45 个百分点")
    expect(page.locator("#event-feed")).to_contain_text("当前已加载的公告中，未发现")
    assert page.locator("#event-feed").inner_text().count("2.04") >= 2
    page.screenshot(path=OUT / "final-volume-review.png")
    page.locator("#return-latest").click()
    expect(page.locator("#daily-price")).to_have_text("206.73")
    expect(page.locator("#event-feed .day-event").first).to_be_visible(timeout=15000)

    # Selecting a real disclosure still opens its source and hindsight-only T+n results.
    event_items = page.locator("#event-feed .day-event")
    anchored = next((event_items.nth(i) for i in range(event_items.count())
                     if (event_items.nth(i).get_attribute("data-date") or "") < "2026-12-17"
                     and event_items.nth(i).get_attribute("data-date")), None)
    assert anchored is not None, "expected at least one loaded, historically anchored disclosure"
    anchored.click()
    expect(page.locator("#side-title")).to_have_text("事件复盘")
    expect(page.locator("#event-feed")).to_contain_text("打开巨潮公告原文", timeout=15000)
    expect(page.locator("#event-feed")).to_contain_text("T+3", timeout=15000)
    expect(page.locator("#return-latest")).to_be_visible()
    page.locator("#return-latest").click()

    page.locator('[data-chart-mode="relative"]').click()
    expect(page.locator("#relative-summary")).to_contain_text("沪深300同期收益", timeout=20000)
    expect(page.locator("#relative-summary")).not_to_contain_text("undefined")
    page.screenshot(path=OUT / "final-benchmark-comparison.png")

    page.locator('[data-chart-mode="ohlc"]').click()
    search_security("600519", "贵州茅台", "1512.00")
    search_security("000858", "五粮液")
    search_security("688981", "中芯国际")
    expect(page.locator("#daily-source")).to_contain_text("腾讯证券")

    page.locator("#save-stock").click()
    page.locator("#watch").scroll_into_view_if_needed()
    page.locator('[data-directory-market="saved"]').click()
    expect(page.locator("#watchlist .watch")).to_have_count(1)
    expect(page.locator("#watchlist .watch strong")).to_have_text("中芯国际")
    page.locator('[data-directory-market="CN"]').click()
    for code in ("600519", "300750", "002594", "600036", "000858", "601318", "688981", "300059", "000001"):
        card = page.locator(f'.watch[data-symbol="{code}"]')
        card.scroll_into_view_if_needed()
        expect(card.locator(".watch-status")).not_to_contain_text("正在读取", timeout=20000)
    page.locator("#watch").screenshot(path=OUT / "final-watchlist.png")

    # A normal reload requests validators for HTML/modules and leaves user preferences intact.
    expect(page.locator("#theme")).to_be_visible()
    page.reload()
    expect(page.locator("#daily-name")).to_have_text("贵州茅台", timeout=20000)
    assert any("/src/dashboard.js" in url and status in (200, 304) and cache == "no-cache, must-revalidate"
               for url, status, cache in assets)
    assert "中芯国际" in page.evaluate("localStorage.getItem('pulse-saved')")
    assert not errors, errors
    assert not console_errors, console_errors
    print("MARKET FINAL UX PASS; assets", assets, "page_errors", errors, "console", console_errors)
    browser.close()
