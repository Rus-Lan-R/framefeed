from datetime import datetime
from pathlib import Path

from fastapi import HTTPException

SCHEMA = Path(__file__).with_name("schema.sql").read_text()
PAGE_SIZE = 20

TIMELINE = """
    SELECT DISTINCT item.post_id, item.published_at
    FROM follows f
    CROSS JOIN LATERAL (
        SELECT post_id, published_at FROM source_posts
        WHERE source_id = f.source_id
          AND (published_at, post_id) < (%(at)s, %(id)s)
        ORDER BY published_at DESC, post_id DESC LIMIT %(limit)s
    ) item
    WHERE f.reader_id = %(reader)s
    ORDER BY published_at DESC, post_id DESC LIMIT %(limit)s
"""
SOURCE = """
    SELECT post_id, published_at FROM source_posts
    WHERE source_id = %(source)s AND (published_at, post_id) < (%(at)s, %(id)s)
    ORDER BY published_at DESC, post_id DESC LIMIT %(limit)s
"""
LATEST = """
    SELECT id AS post_id, published_at FROM posts
    WHERE (published_at, id) < (%(at)s, %(id)s)
    ORDER BY published_at DESC, id DESC LIMIT %(limit)s
"""
DETAIL = "SELECT id AS post_id, published_at FROM posts WHERE id = %(post)s"

# Only fetch metadata for the final page, including the look-ahead row.
CARDS = """
    SELECT p.*, a.name AS author, a.avatar, ARRAY(
        SELECT source_id FROM source_posts
        WHERE post_id = p.id AND source_id <> p.author_id ORDER BY source_id
    ) AS categories
    FROM ({}) AS page JOIN posts p ON p.id = page.post_id
    JOIN sources a ON a.id = p.author_id
    ORDER BY p.published_at DESC, p.id DESC
"""


async def cards(db, *, reader=None, source=None, post=None, cursor=None):
    at, key = "infinity", 0
    if cursor:
        try:
            stamp, raw_id = cursor.split("~")
            at, key = datetime.fromisoformat(stamp), int(raw_id)
            if at.tzinfo is None or not 0 < key < 2**63:
                raise ValueError
        except (ValueError, OverflowError):
            raise HTTPException(400, "Invalid cursor") from None

    query = DETAIL if post else SOURCE if source else TIMELINE if reader else LATEST
    params = dict(at=at, id=key, limit=PAGE_SIZE + 1, reader=reader, source=source, post=post)
    rows = await (await db.execute(CARDS.format(query), params)).fetchall()
    next_cursor = None
    if len(rows) > PAGE_SIZE:
        rows.pop()
        last = rows[-1]
        next_cursor = f"{last['published_at'].isoformat()}~{last['id']}"
    return {"posts": rows, "next": next_cursor}


async def publish(db, author, title, medium, url, categories):
    wanted = set(categories)
    if not wanted or any(not 0 < category < 2**63 for category in wanted):
        raise HTTPException(422, "Invalid categories")
    valid = await db.execute(
        "SELECT id FROM sources WHERE kind = 'category' AND id = ANY(%s)", (list(wanted),)
    )
    if len(await valid.fetchall()) != len(wanted):
        raise HTTPException(422, "Choose at least one valid category")

    row = await (await db.execute(
        """WITH new_post AS (
               INSERT INTO posts (author_id, title, medium, url)
               VALUES (%s, %s, %s, %s) RETURNING id, published_at
           ), linked AS (
               INSERT INTO source_posts
               SELECT s, id, published_at FROM new_post, unnest(%s::bigint[]) s
           )
           SELECT id FROM new_post""",
        (author, title, medium, url, [author, *wanted]),
    )).fetchone()
    return row["id"]
