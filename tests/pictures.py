"""Run against a seeded Framefeed instance with Playwright and Chrome."""

import os

from playwright.sync_api import sync_playwright


def check_picture(page, path, expected_width):
    requests = []
    page.on("request", lambda r: requests.append(r.url) if r.resource_type == "image" else None)
    response = page.goto(os.getenv("ORIGIN", "http://localhost:8080") + path)
    assert "<picture>" in response.text()
    picture = page.locator("article .image picture").first
    image = picture.locator("img")
    image.evaluate("image => image.decode()")
    selected = image.evaluate("image => image.currentSrc")
    candidates = picture.locator("source").evaluate("""source =>
        source.srcset.split(',').map(candidate => {
            const [url, width] = candidate.trim().split(' ')
            return [new URL(url, document.baseURI).href, width]
        })
    """)
    assert dict(candidates)[selected] == f"{expected_width}w"
    urls = {url for url, _ in candidates} | {image.evaluate("image => image.src")}
    assert [url for url in requests if url in urls] == [selected]
    assert image.bounding_box() == picture.bounding_box()
    assert image.get_attribute("fetchpriority") == "high"
    if path == "/":
        assert page.locator(".gallery picture img").nth(1).get_attribute("loading") == "lazy"
        assert page.locator(".video-card picture source").first.get_attribute("srcset")


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        try:
            for width, scale, path, expected in [
                (1280, 1, "/", 400),
                (820, 1, "/", 400),
                (390, 2, "/", 720),
                (1440, 1, "/posts/100", 800),
            ]:
                page = browser.new_page(viewport={"width": width, "height": 800},
                                        device_scale_factor=scale, reduced_motion="reduce")
                check_picture(page, path, expected)
                page.close()
        finally:
            browser.close()
