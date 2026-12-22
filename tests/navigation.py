"""Run with Playwright for Python and Chromium against a seeded local instance."""

import os

from playwright.sync_api import expect, sync_playwright


def check_navigation(page):
    origin = os.getenv("ORIGIN", "http://localhost:8080")
    documents = []
    page.on("request", lambda req: documents.append(req.url) if req.resource_type == "document" else None)
    response = page.goto(f"{origin}/sources/5", wait_until="networkidle")
    html = response.text()
    assert html.count("<title>") == 1
    assert "<title>Dusk · Framefeed</title>" in html.split("</head>")[0]

    page.evaluate("""() => {
      window.titleChanges = [document.title]
      new MutationObserver(() => {
        if (document.title !== titleChanges.at(-1)) titleChanges.push(document.title)
      }).observe(document.head, { subtree: true, childList: true, characterData: true })
    }""")
    button = page.locator(".heading form button")
    original = button.bounding_box()
    image = page.locator("article .image img").first.element_handle()
    for label in ["Follow", "Unfollow", "Follow", "Unfollow"]:
        button.click()
        expect(button).to_have_text(label)
        expect(button).to_be_enabled()
        assert button.bounding_box() == original
        assert image.evaluate("node => node.isConnected")

    page.get_by_role("link", name="My feed").click()
    expect(page.locator("h1")).to_have_text("My feed")
    page.get_by_role("link", name="Discover").click()
    expect(page.locator("h1")).to_have_text("Discover")
    page.locator(".filters").get_by_text("Coast").click()
    expect(page).to_have_title("Coast · Framefeed")
    assert page.evaluate("titleChanges") == ["Dusk · Framefeed", "Framefeed", "Coast · Framefeed"]

    page.locator(".more").scroll_into_view_if_needed()
    cards = page.locator(".gallery article")
    card = cards.nth(23)
    expect(card).to_be_attached()
    card.locator(".image").scroll_into_view_if_needed()
    count = cards.count()
    title = card.locator("h2").inner_text()
    offset = page.evaluate("scrollY")
    card.locator(".image").click()
    expect(page).to_have_title(f"{title} · Framefeed")
    page.go_back()
    expect(page).to_have_title("Coast · Framefeed")
    expect(cards).to_have_count(count)
    page.wait_for_function("y => Math.abs(scrollY - y) <= 1", arg=offset)
    assert "" not in page.evaluate("titleChanges")
    assert len(documents) == 1


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            check_navigation(browser.new_page(viewport={"width": 1280, "height": 800}))
        finally:
            browser.close()
