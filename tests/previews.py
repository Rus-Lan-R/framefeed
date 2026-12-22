"""Run with Playwright for Python and Google Chrome against the seeded demo."""

import os

from playwright.sync_api import expect, sync_playwright


def check_previews(page):
    origin = os.getenv("ORIGIN", "http://localhost:8080")
    media = set()

    def capture(request):
        if request.resource_type == "media":
            media.add(request.url)

    page.on("request", capture)
    page.emulate_media(reduced_motion="reduce")
    page.goto(f"{origin}/sources/5", wait_until="networkidle")
    cards = page.locator(".video-card")
    expect(cards.first.locator("img")).to_be_visible()
    expect(page.locator("video")).to_have_count(0)
    assert not media

    # The viewport fits two videos. Only one should fetch media or play.
    frame = cards.first.bounding_box()
    page.emulate_media(reduced_motion="no-preference")
    page.wait_for_function("document.querySelector('.preview')?.currentTime > 0")
    expect(page.locator("video")).to_have_count(1)
    assert len(media) == 1
    video = cards.first.locator("video")
    assert video.evaluate("v => v.muted && v.playsInline && v.loop")
    cards.first.get_by_role("button", name="Pause preview", exact=False).click()
    expect(video).to_have_js_property("paused", True)
    cards.first.get_by_role("button", name="Play preview", exact=False).click()
    expect(video).to_have_js_property("paused", False)
    assert cards.first.bounding_box() == frame

    page.mouse.wheel(0, round(frame["y"] + frame["height"] * 0.5))
    expect(video).to_have_count(0)
    expect(cards.nth(1).locator("button")).to_have_text("Pause")
    assert len(media) == 2
    cards.nth(1).locator(".image").click()
    expect(page.locator(".detail video[controls]")).to_have_js_property("paused", True)


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        try:
            check_previews(browser.new_page(viewport={"width": 1050, "height": 1410}))
        finally:
            browser.close()
