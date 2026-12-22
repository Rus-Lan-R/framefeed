import asyncio
import hashlib
import os
import secrets
from contextlib import asynccontextmanager
from typing import Literal

import httpx
from fastapi import FastAPI, Form, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool, PoolTimeout
from pydantic import HttpUrl

from demo import seed
from feed import SCHEMA, cards, publish

ORIGIN = os.getenv("ORIGIN", "http://localhost:8080")


@asynccontextmanager
async def lifespan(app):
    pool = AsyncConnectionPool(
        os.environ["DATABASE_URL"], open=False, min_size=1, max_size=10,
        kwargs={"row_factory": dict_row}, timeout=0.15,
    )
    async with pool, httpx.AsyncClient(
        base_url=os.getenv("COMMENTS_URL", "http://localhost:8001"),
        timeout=httpx.Timeout(pool=0.02, connect=0.05, write=0.03, read=0.15),
        limits=httpx.Limits(max_connections=10),
    ) as client:
        # Cold starts can take longer than the request-time pool budget.
        await pool.wait(timeout=10)
        async with pool.connection() as db:
            await db.execute(SCHEMA)
            if os.getenv("DEMO_CONTENT", "1") == "1":
                await seed(db)
        app.state.pool = pool
        app.state.comments = client
        yield


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None)


async def viewer(db, request, csrf=None):
    token = request.cookies.get("reader", "")
    user = None
    if token:
        result = await db.execute(
            """SELECT s.author_id AS id, a.name, s.csrf
               FROM sessions s JOIN sources a ON a.id = s.author_id
               WHERE token_hash = %s AND expires_at > now()""",
            (hashlib.sha256(token.encode()).digest(),),
        )
        user = await result.fetchone()
    if csrf is not None:
        if not user:
            raise HTTPException(401, "Start a session first")
        if not secrets.compare_digest(csrf.encode(), user["csrf"].encode()):
            raise HTTPException(403, "Invalid form token")
    return user


def after_post(request: Request, location: str):
    if request.headers.get("accept") == "application/json":
        return JSONResponse({"location": location}, headers={"Cache-Control": "no-store"})
    return RedirectResponse(location, 303)


@app.post("/api/session")
async def start(request: Request, source: int | None = Query(None, gt=0, lt=2**63)):
    if request.headers.get("origin") != ORIGIN:
        raise HTTPException(403, "Unexpected origin")
    response = after_post(request, f"/sources/{source}" if source else "/")
    token = secrets.token_urlsafe()
    async with app.state.pool.connection() as db:
        if await viewer(db, request):
            return response
        author = await (await db.execute(
            "INSERT INTO sources (kind, name) VALUES ('author', %s) RETURNING id",
            (f"Reader {secrets.token_hex(3)}",),
        )).fetchone()
        await db.execute(
            "INSERT INTO sessions (token_hash, author_id, csrf) VALUES (%s, %s, %s)",
            (hashlib.sha256(token.encode()).digest(), author["id"], secrets.token_urlsafe()),
        )
    response.set_cookie("reader", token, httponly=True, samesite="lax",
                        secure=ORIGIN.startswith("https://"), max_age=86400)
    return response


@app.post("/api/sources/{source_id}/{action}")
async def follow(request: Request, source_id: int, action: Literal["follow", "unfollow"],
                 csrf: str = Form()):
    if not 0 < source_id < 2**63:
        raise HTTPException(404, "Source not found")
    async with app.state.pool.connection() as db:
        user = await viewer(db, request, csrf)
        if not await (await db.execute("SELECT id FROM sources WHERE id = %s", (source_id,))).fetchone():
            raise HTTPException(404, "Source not found")
        query = ("INSERT INTO follows VALUES (%s, %s) ON CONFLICT DO NOTHING"
                 if action == "follow" else "DELETE FROM follows WHERE reader_id = %s AND source_id = %s")
        await db.execute(query, (user["id"], source_id))
    return after_post(request, f"/sources/{source_id}")


@app.post("/api/posts")
async def create(request: Request, title: str = Form(max_length=100), url: HttpUrl = Form(),
                 medium: Literal["photo", "video"] = Form(), categories: list[int] = Form(),
                 csrf: str = Form()):
    if url.scheme != "https" or url.username or url.password or not title.strip():
        raise HTTPException(422, "Provide a title and a public HTTPS media URL")
    async with app.state.pool.connection() as db:
        user = await viewer(db, request, csrf)
        post = await publish(db, user["id"], title.strip(), medium, str(url), categories)
    return after_post(request, f"/posts/{post}")


async def comments(post_id):
    try:
        async with asyncio.timeout(0.2):
            response = await app.state.comments.get(f"/posts/{post_id}")
            response.raise_for_status()
            items = response.json()
            if isinstance(items, list) and all(isinstance(item, str) for item in items):
                return items
    except (TimeoutError, httpx.HTTPError, ValueError):
        pass
    return None


async def page_data(request, source_id, post_id, personal, cursor):
    async with app.state.pool.connection() as db:
        user = await viewer(db, request)
        if personal and not user:
            raise HTTPException(401, "Start a session first")
        categories = await (await db.execute(
            "SELECT id, name FROM sources WHERE kind = 'category' ORDER BY id"
        )).fetchall()
        source = None
        if source_id:
            source = await (await db.execute(
                """SELECT id, name, kind, avatar, EXISTS (
                       SELECT FROM follows WHERE reader_id = %s AND source_id = sources.id
                   ) AS following FROM sources WHERE id = %s""",
                (user["id"] if user else None, source_id),
            )).fetchone()
            if not source:
                raise HTTPException(404, "Source not found")
        data = await cards(db, reader=user["id"] if personal else None,
                           source=source_id, post=post_id, cursor=cursor)
        if post_id and not data["posts"]:
            raise HTTPException(404, "Post not found")
        return dict(data, user=user, categories=categories, source=source)


@app.get("/api/sitemap")
async def sitemap():
    async with app.state.pool.connection() as db:
        rows = await db.execute("""
            SELECT '/sources/' || id AS path FROM sources s
            WHERE kind = 'category' OR EXISTS (SELECT FROM source_posts WHERE source_id = s.id)
            UNION ALL
            SELECT '/posts/' || id FROM (SELECT id FROM posts ORDER BY published_at DESC, id DESC LIMIT 10000) recent
        """)
        return [r["path"] for r in await rows.fetchall()]


@app.get("/api/page")
async def page(request: Request, response: Response, source: int | None = None, post: int | None = None,
               personal: bool = False, cursor: str | None = None):
    response.headers["Cache-Control"] = "private, no-store"
    if sum((source is not None, post is not None, personal)) > 1 or any(
        i is not None and not 0 < i < 2**63 for i in (source, post)
    ):
        raise HTTPException(400, "Invalid view")
    task = asyncio.create_task(comments(post)) if post else None
    try:
        async with asyncio.timeout(0.4):
            async with asyncio.timeout(0.3):
                data = await page_data(request, source, post, personal, cursor)
            if task:
                data["comments"] = await task
            return data
    except (TimeoutError, PoolTimeout):
        raise HTTPException(503, "Page temporarily unavailable") from None
    finally:
        if task and not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
