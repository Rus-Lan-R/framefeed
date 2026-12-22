import os
from pathlib import Path

import httpx

from gallery import AUTHORS, CATEGORIES, CLIPS_AFTER, COLLECTION, ORIGINAL_POSTS, POSTS


ASSETS = {}


def media(name, remote):
    ASSETS[name] = remote
    if os.getenv("LOCAL_MEDIA") == "1":
        return f"/stock/{name}"
    return remote


def photo(key, *, avatar=False, thumbnail=False):
    size = "w=540&h=675" if thumbnail else "w=960&h=1200"
    if avatar:
        size = "w=96&h=96&crop=faces"
    name = f"sm-{key}.webp" if thumbnail else f"{key}.webp"
    return media(name, f"https://images.unsplash.com/photo-{key}?{size}&fit=crop&fm=webp&q=77")


def clip(filename):
    key = filename.split("-", 1)[0]
    url = media(f"{key}.mp4", f"https://videos.pexels.com/video-files/{key}/{filename}.mp4")
    image = f"https://images.pexels.com/videos/{key}/free-video-{key}.jpg?auto=compress&cs=tinysrgb"
    poster = media(f"{key}.jpg", f"{image}&w=720")
    # Keep the landscape poster for the player and crop before resizing feed cards.
    media(f"{key}-cover.webp", f"{image}&w=960&h=1200&fit=crop&fm=webp")
    return url, poster, f"https://www.pexels.com/video/{key}/"


def records():
    authors = [(i, name, photo(key, avatar=True)) for i, (name, key) in AUTHORS.items()]
    # Place each new post five hours behind an original, leaving room for clips at 3.5 hours.
    timeline = {post[0]: (anchor, 3.5) for anchor, post in CLIPS_AFTER.items()}
    newest = ORIGINAL_POSTS[0][0]
    for index, post in enumerate(COLLECTION):
        timeline[post[0]] = (newest, 5 + index * 7)
    rows = []
    for post_id, author, _, title, key, original, _ in POSTS:
        if original:
            url = photo(key)
            preview = photo(key, thumbnail=True)
            credit = f"https://unsplash.com/photos/{original}"
        else:
            url, preview, credit = clip(key)
        anchor, hours = timeline.get(post_id, (None, 0))
        age = len(ORIGINAL_POSTS) + 1 - (anchor or post_id)
        rows.append((post_id, author, title, 'photo' if original else 'video',
                     url, preview, credit, hours, anchor, age))
    return authors, rows


async def seed(db):
    authors, rows = records()
    async with db.cursor() as cur:
        await cur.executemany("""
            INSERT INTO sources(id, kind, name, avatar) VALUES (%s, 'author', %s, %s)
            ON CONFLICT (id) DO UPDATE SET avatar = excluded.avatar
            WHERE sources.avatar IS DISTINCT FROM excluded.avatar
        """, authors)
        await cur.executemany("""
            INSERT INTO sources(id, kind, name) VALUES (%s, 'category', %s)
            ON CONFLICT DO NOTHING
        """, CATEGORIES.items())

        last_id = max(row[0] for row in rows)
        await cur.execute("""
            SELECT setval('posts_id_seq', %s) FROM posts_id_seq
            WHERE last_value < %s OR (last_value = %s AND NOT is_called)
        """, (last_id, last_id, last_id))
        # Anchor new entries to the existing timeline, including on older installations.
        await cur.executemany("""
            INSERT INTO posts(id, author_id, title, medium, url, preview, credit, published_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, COALESCE(
                (SELECT published_at - %s * interval '1 hour' FROM posts WHERE id = %s),
                now() - %s * interval '7 hours'
            ))
            ON CONFLICT (id) DO UPDATE SET title = excluded.title, url = excluded.url,
                preview = excluded.preview, credit = excluded.credit
            WHERE posts.url LIKE '/prints/%%' OR
                (posts.credit = excluded.credit AND (posts.url, posts.preview) IS DISTINCT FROM (excluded.url, excluded.preview))
        """, rows)
        await cur.executemany("""
            INSERT INTO source_posts
            SELECT unnest(%s::bigint[]), id, published_at FROM posts
            WHERE id = %s AND credit IS NOT NULL ON CONFLICT DO NOTHING
        """, [([author, *tags], post_id) for post_id, author, tags, *_ in POSTS])


if __name__ == "__main__":
    # Optional offline preview. Run once, then start the API with LOCAL_MEDIA=1.
    records()
    directory = Path(__file__).resolve().parents[1] / "web/public/stock"
    directory.mkdir(parents=True, exist_ok=True)
    with httpx.Client(timeout=20, follow_redirects=True) as client:
        for name, url in ASSETS.items():
            dest = directory / name
            if not dest.exists():
                response = client.get(url)
                response.raise_for_status()
                if not response.headers.get("content-type", "").startswith(("image/", "video/")):
                    raise ValueError(f"Invalid media for {name}")
                temp = dest.with_suffix(".part")
                temp.write_bytes(response.content)
                temp.replace(dest)
