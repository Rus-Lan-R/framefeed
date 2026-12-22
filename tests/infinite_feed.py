"""Run with Playwright and Chrome against the seeded feed."""

import os

from playwright.sync_api import expect, sync_playwright


ORIGIN = os.getenv("ORIGIN", "http://localhost:8080")
TOTAL = 500
PAGE_SIZE = 20


def approach_end(page):
    return page.locator(".pager").evaluate("""marker => {
        window.scrollBy(0, marker.getBoundingClientRect().top - innerHeight - 800)
        return scrollY
    }""")


def check_feed(page):
    requests = []
    page.on("request", lambda r: requests.append(r.url) if "/api/page?" in r.url else None)
    page.goto(ORIGIN, wait_until="networkidle")
    cards = page.locator(".gallery article")
    expect(cards).to_have_count(PAGE_SIZE)
    expect(page.locator(".more")).to_have_count(0)
    assert not requests

    for start in range(PAGE_SIZE, TOTAL, PAGE_SIZE):
        offset = approach_end(page)
        expect(cards).to_have_count(start + PAGE_SIZE)
        assert page.evaluate("scrollY") == offset
        assert cards.nth(start).evaluate("card => card.getBoundingClientRect().top > innerHeight")
        expect(cards.nth(start).locator(".image img")).to_have_attribute("loading", "eager")
        expect(cards.nth(start + 3).locator(".image img")).to_have_attribute("loading", "lazy")

    expect(page.locator(".pager")).to_have_count(0)
    assert len(requests) == len(set(requests)) == TOTAL // PAGE_SIZE - 1
    links = cards.locator(".image").evaluate_all("links => links.map(a => a.href)")
    assert len(set(links)) == TOTAL

    # Restore the same point in the last batch on Back.
    card = cards.nth(TOTAL - 4)
    card.locator(".image").scroll_into_view_if_needed()
    offset = page.evaluate("scrollY")
    card.locator(".image").click()
    expect(page.locator(".detail")).to_be_visible()
    page.go_back()
    expect(cards).to_have_count(TOTAL)
    page.wait_for_function("y => Math.abs(scrollY - y) <= 1", arg=offset)
    assert len(requests) == TOTAL // PAGE_SIZE - 1


def check_retry(page):
    page.route("**/api/page?*", lambda route: route.fulfill(status=503), times=1)
    page.goto(ORIGIN, wait_until="networkidle")
    offset = approach_end(page)
    alert = page.locator(".pager").get_by_role("alert")
    expect(alert).to_be_visible()
    expect(page.locator(".gallery article")).to_have_count(20)
    assert page.evaluate("scrollY") == offset
    page.get_by_role("button", name="Try again").click()
    expect(page.locator(".gallery article")).to_have_count(40)
    expect(alert).to_have_count(0)


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        try:
            for width in (1280, 390):
                page = browser.new_page(viewport={"width": width, "height": 800}, reduced_motion="reduce")
                if width == 390:
                    page.add_init_script("Object.defineProperty(navigator, 'hardwareConcurrency', {value: 2})")
                check_feed(page)
                page.close()
            page = browser.new_page(reduced_motion="reduce")
            check_retry(page)
            page.close()
            page = browser.new_page(java_script_enabled=False)
            page.goto(ORIGIN)
            page.locator(".more").click()
            expect(page.locator(".gallery article")).to_have_count(20)
            assert "?cursor=" in page.url
        finally:
            browser.close()
