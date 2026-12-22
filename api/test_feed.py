import asyncio
import os
import secrets
import unittest
from unittest.mock import patch

import httpx
import psycopg
from psycopg.conninfo import make_conninfo

from demo import seed
from gallery import AUTHORS, CATEGORIES, CLIPS_AFTER, POSTS
from main import ORIGIN, app


FIXTURES = """
INSERT INTO sources (id, kind, name) VALUES
    (1, 'author', 'Maya Cole'), (2, 'author', 'Theo Park'),
    (3, 'category', 'Coast'), (4, 'category', 'Mountains'), (5, 'category', 'Dusk')
ON CONFLICT DO NOTHING;

INSERT INTO posts (id, author_id, title, medium, url, published_at) VALUES
    (1, 1, 'Low tide', 'photo', '/prints/tide.svg', now() - interval '2 days'),
    (2, 2, 'Beyond the ridge', 'photo', '/prints/ridge.svg', now() - interval '1 day'),
    (3, 1, 'The last ferry', 'photo', '/prints/ferry.svg', now() - interval '1 day')
ON CONFLICT DO NOTHING;

INSERT INTO source_posts
SELECT s, p.id, p.published_at
FROM posts p JOIN (VALUES (1,1), (3,1), (2,2), (4,2), (5,2), (1,3), (3,3), (5,3))
    AS seed(s, post) ON p.id = seed.post
ON CONFLICT DO NOTHING;
"""


class FeedTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        schema = "test_" + secrets.token_hex(8)
        dsn = os.environ["DATABASE_URL"]
        db = await psycopg.AsyncConnection.connect(dsn, autocommit=True)
        self.addAsyncCleanup(db.close)
        await db.execute(f"CREATE SCHEMA {schema}")
        self.addAsyncCleanup(db.execute, f"DROP SCHEMA {schema} CASCADE")
        test_dsn = make_conninfo(dsn, options=f"-c search_path={schema}")
        self.enterContext(patch.dict(os.environ, DATABASE_URL=test_dsn, DEMO_CONTENT="0"))
        await self.enterAsyncContext(app.router.lifespan_context(app))
        async with app.state.pool.connection() as db:
            await db.execute(FIXTURES)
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

    async def test_enhanced_forms_keep_the_same_session_and_skip_redirects(self):
        self.client.cookies.clear()
        headers = {"Accept": "application/json"}

        async def submit(path, **fields):
            result = await self.client.post(path, headers=headers, data=fields)
            self.assertEqual(result.status_code, 200)
            self.assertEqual(result.headers["cache-control"], "no-store")
            return result.json()["location"]

        self.assertEqual(await submit("/api/session?source=3"), "/sources/3")
        csrf = (await self.get())["user"]["csrf"]
        bad = await self.client.post("/api/sources/3/follow", headers=headers, data={"csrf": "bad"})
        self.assertEqual(bad.status_code, 403)
        for action in ("follow", "follow", "unfollow"):
            location = await submit(f"/api/sources/3/{action}", csrf=csrf)
            self.assertEqual(location, "/sources/3")
            self.assertEqual((await self.get(source=3))["source"]["following"], action == "follow")

        location = await submit("/api/posts", csrf=csrf, title="Sunrise", medium="photo",
                                url="https://example.org/photo.jpg", categories=[3])
        post = (await self.get())["posts"][0]
        self.assertEqual(location, f"/posts/{post['id']}")
        self.assertEqual(post["title"], "Sunrise")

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

    async def test_gallery_upgrade_and_reseed(self):
        await self.follow(3)
        async with app.state.pool.connection() as db:
            await seed(db)
            await seed(db)
        posts = []
        page = await self.get()
        while True:
            self.assertEqual(len(page['posts']), 20)
            self.assertTrue(any(p['medium'] == 'video' for p in page['posts']))
            posts.extend(page['posts'])
            if not page['next']:
                break
            self.assertLess(len(posts), len(POSTS))
            page = await self.get(cursor=page['next'])
        self.assertEqual(len(posts), 500)
        for field in ('id', 'title', 'url', 'credit'):
            self.assertEqual(len({p[field] for p in posts}), len(POSTS), field)
        self.assertEqual(len({p['avatar'] for p in posts}), len(AUTHORS))
        self.assertEqual(sum(p['medium'] == 'video' for p in posts), 43)
        self.assertTrue(all(p['preview'] and p['credit'] and p['avatar'] for p in posts))
        self.assertTrue((await self.get(source=3))['source']['following'])
        new = await self.client.post('/api/posts', data={
            'title': 'First upload', 'medium': 'photo', 'url': 'https://example.org/p.jpg',
            'categories': [3], 'csrf': self.user['csrf'],
        })
        self.assertEqual(new.status_code, 303)
        self.assertEqual((await self.get(personal=True))['posts'][0]['title'], 'First upload')

    async def test_new_clips_use_the_existing_timeline(self):
        async with app.state.pool.connection() as db:
            anchor = 96
            clip_id = CLIPS_AFTER[anchor][0]
            await db.execute("""
                INSERT INTO posts(id, author_id, title, medium, url, published_at) VALUES
                    (%s, 1, 'Older', 'photo', '/prints/old.svg', now() - interval '90 days'),
                    (101, 1, 'My upload', 'photo', 'https://example.org/photo.jpg', now())
            """, (anchor,))
            await seed(db)
            result = await db.execute("""
                SELECT a.published_at - c.published_at AS gap FROM posts a, posts c
                WHERE a.id = %s AND c.id = %s
            """, (anchor, clip_id))
            self.assertEqual((await result.fetchone())['gap'].total_seconds(), 3.5 * 3600)
        self.assertEqual((await self.get())['posts'][0]['title'], 'My upload')

    async def test_sitemap_excludes_private_and_empty_pages(self):
        async with app.state.pool.connection() as db:
            await seed(db)
        paths = (await self.client.get('/api/sitemap')).json()
        self.assertEqual(len(set(paths)), len(POSTS) + len(AUTHORS) + len(CATEGORIES))
        self.assertIn('/posts/100', paths)
        self.assertIn('/sources/3', paths)
        self.assertNotIn('/feed', paths)
        self.assertNotIn(f"/sources/{self.user['id']}", paths)
