import asyncio
import os
import secrets
import unittest
from unittest.mock import patch

import httpx
import psycopg
from psycopg.conninfo import make_conninfo

from main import ORIGIN, app


class FeedTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        schema = "test_" + secrets.token_hex(8)
        dsn = os.environ["DATABASE_URL"]
        db = await psycopg.AsyncConnection.connect(dsn, autocommit=True)
        self.addAsyncCleanup(db.close)
        await db.execute(f"CREATE SCHEMA {schema}")
        self.addAsyncCleanup(db.execute, f"DROP SCHEMA {schema} CASCADE")
        test_dsn = make_conninfo(dsn, options=f"-c search_path={schema}")
        self.enterContext(patch.dict(os.environ, DATABASE_URL=test_dsn))
        await self.enterAsyncContext(app.router.lifespan_context(app))
        self.client = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url=ORIGIN, headers={"Origin": ORIGIN},
        ))
        login = await self.client.post("/api/session?source=1")
        self.assertEqual(login.status_code, 303)
        self.assertEqual(login.headers["location"], "/sources/1")
        self.user = (await self.get())["user"]

    async def get(self, **params):
        response = await self.client.get("/api/page", params=params)
        response.raise_for_status()
        return response.json()

    async def follow(self, source, action="follow"):
        result = await self.client.post(f"/api/sources/{source}/{action}",
                                        data={"csrf": self.user["csrf"]})
        self.assertEqual(result.status_code, 303)

    async def test_overlapping_sources(self):
        for source in (1, 3, 5, 1):
            await self.follow(source)
        data = await self.get(personal=True)
        self.assertEqual([p["id"] for p in data["posts"]], [3, 2, 1])
        await self.follow(1, "unfollow")
        self.assertEqual(len((await self.get(personal=True))["posts"]), 3)
        self.client.cookies.clear()
        self.assertEqual((await self.client.get("/api/page?personal=true")).status_code, 401)
        await self.client.post("/api/session")
        self.assertEqual((await self.get(personal=True))["posts"], [])

    async def test_cursor_while_publishing(self):
        await self.follow(3)
        async with app.state.pool.connection() as db:
            await db.execute("""
                WITH batch AS (
                    INSERT INTO posts(author_id, title, medium, url)
                    SELECT 1, n::text, 'photo', '/prints/tide.svg' FROM generate_series(1,41) AS n
                    RETURNING id, published_at
                )
                INSERT INTO source_posts SELECT 3, id, published_at FROM batch
            """)
        first = await self.get(personal=True)
        data = dict(title="New", medium="video", url="https://example.org/new.mp4",
                    categories=[3, 5, 3], csrf=self.user["csrf"])
        response = await self.client.post("/api/posts", data=data)
        self.assertEqual(response.status_code, 303)
        fresh = (await self.get(personal=True))["posts"][0]
        self.assertEqual((fresh["title"], fresh["categories"]), ("New", [3, 5]))
        self.assertEqual((await self.get(source=self.user["id"]))["posts"], [fresh])
        second = await self.get(personal=True, cursor=first["next"])
        third = await self.get(personal=True, cursor=second["next"])
        pages = [first, second, third]
        self.assertEqual([len(p["posts"]) for p in pages], [20, 20, 3])
        self.assertIsNone(third["next"])
        ids = [post["id"] for page in pages for post in page["posts"]]
        self.assertEqual(ids, list(range(140, 99, -1)) + [3, 1])

    async def test_invalid_input(self):
        bad = await self.client.post("/api/sources/1/follow", data={"csrf": "invalid"})
        self.assertEqual(bad.status_code, 403)
        self.assertFalse((await self.get(source=1))["source"]["following"])
        self.assertEqual((await self.client.get("/api/page?cursor=bad")).status_code, 400)
        data = dict(title="Test", medium="photo", url="https://example.org/p.jpg",
                    categories=[1, 3], csrf=self.user["csrf"])
        self.assertEqual((await self.client.post("/api/posts", data=data)).status_code, 422)
        self.assertEqual(len((await self.get())["posts"]), 3)

    async def test_slow_comments(self):
        async def slow(path):
            await asyncio.sleep(3)
            raise AssertionError("The request should have been cancelled")

        with patch.object(app.state.comments, "get", slow):
            page = await asyncio.wait_for(self.get(post=3), timeout=1)
        self.assertIsNone(page["comments"])
        self.assertEqual(page["posts"][0]["id"], 3)

    async def test_empty_comments_are_distinct_from_failure(self):
        with patch.object(app.state.comments, "get", return_value=httpx.Response(
            200, json=[], request=httpx.Request("GET", "http://comments/posts/1")
        )):
            self.assertEqual((await self.get(post=1))["comments"], [])
