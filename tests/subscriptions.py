"""Exercise native subscription forms with JavaScript disabled or delayed."""

import asyncio
import os
from time import monotonic

from playwright.async_api import async_playwright, expect


ORIGIN = os.getenv("ORIGIN", "http://localhost:8080").rstrip("/")


async def check(browser, delay):
    context = await browser.new_context(
        java_script_enabled=bool(delay), viewport={"width": 390, "height": 844},
        reduced_motion="reduce",
    )
    try:
        page = await context.new_page()
        profile = ORIGIN + "/sources/1"
        for _ in range(2):
            guest = await context.request.get(profile)
        assert guest.headers["x-cache"] == "HIT"
        assert 'name="csrf"' not in await guest.text()
        login = await context.request.post(
            ORIGIN + "/api/session", headers={"Origin": ORIGIN}, max_redirects=0,
        )
        assert login.status == 303
        blocked = []

        async def hold_script(route):
            blocked.append(monotonic())
            await asyncio.sleep(delay)
            await route.continue_()

        if delay:
            await page.route("**/_next/static/**/*.js*", hold_script)
        response = await page.goto(profile, wait_until="commit")
        assert response.headers["x-cache"] == "BYPASS"
        button = page.locator(".heading button")
        await expect(button).to_have_text("Follow")
        token = await page.locator(".heading input[name=csrf]").input_value()
        assert token not in await guest.text()
        start = monotonic()
        target = ORIGIN + "/api/sources/1/follow"
        async with page.expect_response(target) as pending:
            await button.click(no_wait_after=True)
        result = await pending.value
        assert result.status == 303 and result.headers["location"] == "/sources/1"
        await expect(button).to_have_text("Unfollow")
        if delay:
            assert blocked and monotonic() - min(blocked) < delay
        print(f"Script delay {delay or 'disabled'}: follow confirmed in {monotonic()-start:.2f}s")

        repeat = await context.request.post(
            target, form={"csrf": token}, headers={"Origin": ORIGIN}, max_redirects=0,
        )
        assert repeat.status == 303
        feed = ORIGIN + "/api/page?personal=true"
        posts = (await (await context.request.get(feed)).json())["posts"]
        assert posts and all(p["author_id"] == 1 for p in posts)
        assert len({p["id"] for p in posts}) == len(posts)
        await button.click(no_wait_after=True)
        await expect(button).to_have_text("Follow")
        assert not (await (await context.request.get(feed)).json())["posts"]
    finally:
        await context.close()


async def main():
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(channel="chrome")
        try:
            await check(browser, 0)
            await check(browser, 7)
        finally:
            await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
