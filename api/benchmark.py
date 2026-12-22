"""Run with DATABASE_URL pointing at a local test database. Only the temporary schema is modified."""

import argparse
import asyncio
import math
import os
import secrets
import socket
import time
from statistics import median
from unittest.mock import patch

import httpx
import psycopg
import uvicorn
from psycopg.conninfo import make_conninfo

from main import ORIGIN, app

# 997 authors, 24 categories. The timestamp ties and overlapping sources exercise the cursor.
BATCH = """
    WITH items AS (
        INSERT INTO posts (author_id, title, medium, url, published_at)
        SELECT 1 + n %% 997, 'Frame ' || n, 'photo', '/test.webp',
               now() - (n / 3) * interval '1 minute'
        FROM generate_series(%s::int, %s::int) n
        RETURNING id, author_id, published_at
    )
    INSERT INTO source_posts
    SELECT s, id, published_at FROM items
    CROSS JOIN LATERAL unnest(ARRAY[author_id, 1001 + id %% 24,
        CASE WHEN id %% 3 = 0 THEN 1001 + (id + 7) %% 24 END]) s
    WHERE s IS NOT NULL
"""


async def populate():
    async with app.state.pool.connection() as db:
        await db.execute("""
            SET LOCAL max_parallel_workers_per_gather = 0;
            INSERT INTO sources(id, kind, name)
            SELECT n, 'author', 'Author ' || n FROM generate_series(1,997) n;
            INSERT INTO sources(id, kind, name)
            SELECT n, 'category', 'Category ' || n FROM generate_series(1001,1024) n;
            ALTER TABLE sources ALTER COLUMN id RESTART WITH 2000;
        """)
        for start in range(1, 100001, 2000):
            await db.execute(BATCH, (start, start + 1999))
            await asyncio.sleep(0.045)
        await db.execute('ANALYZE posts; ANALYZE source_posts; ANALYZE sources')
        counts = await (await db.execute("""
            SELECT (SELECT count(*) FROM posts) posts, (SELECT count(*) FROM source_posts) links
        """)).fetchone()
        print(counts, flush=True)
        assert counts['posts'] == 100000


async def measure(client, url, count=40, concurrency=1, expected_cache=None):
    async def request():
        start = time.perf_counter()
        response = await client.get(url)
        duration = (time.perf_counter() - start) * 1000
        response.raise_for_status()
        if expected_cache:
            assert response.headers['x-cache'] == expected_cache
        else:
            assert len(response.json()['posts']) == 20
        return duration

    await request()
    times = []
    for _ in range(count // concurrency):
        times.extend(await asyncio.gather(*(request() for _ in range(concurrency))))
        await asyncio.sleep(0.075)
    p95 = sorted(times)[math.ceil(len(times) * .95) - 1]
    print(f"{expected_cache or 'Personal feed'}: n={len(times)} concurrent={concurrency} "
          f"median={median(times):.2f}ms p95={p95:.2f}ms max={max(times):.2f}ms", flush=True)


async def run(base):
    async with httpx.AsyncClient(base_url=base, headers={'Origin': ORIGIN}) as client:
        await populate()
        login = await client.post('/api/session')
        assert login.status_code == 303
        user = (await client.get('/api/page')).json()['user']
        async with app.state.pool.connection() as db:
            await db.execute("""
                INSERT INTO follows SELECT %s, unnest(ARRAY(SELECT generate_series(1,45)) || ARRAY[1001,1002,1003])
            """, (user['id'],))
            await db.execute('ANALYZE follows')
        url = '/api/page?personal=true'
        keys = []
        params = {}
        for _ in range(5):
            data = (await client.get('/api/page', params={'personal': 'true', **params})).json()
            keys.extend((post['published_at'], post['id']) for post in data['posts'])
            params = {'cursor': data['next']}
        assert len(keys) == 100 and keys == sorted(set(keys), reverse=True)
        for concurrency in [1, 4]:
            await measure(client, url, count=80, concurrency=concurrency)


async def main():
    schema = 'bench_' + secrets.token_hex(6)
    dsn = os.environ['DATABASE_URL']
    async with await psycopg.AsyncConnection.connect(dsn, autocommit=True) as db:
        await db.execute(f'CREATE SCHEMA {schema}')
        try:
            isolated = make_conninfo(dsn, options=f'-c search_path={schema}')
            with patch.dict(os.environ, DATABASE_URL=isolated, DEMO_CONTENT='0'), socket.socket() as sock:
                sock.bind(('127.0.0.1', 0))
                server = uvicorn.Server(uvicorn.Config(app, log_level='warning', access_log=False))
                task = asyncio.create_task(server.serve(sockets=[sock]))
                try:
                    while not server.started:
                        if task.done():
                            raise RuntimeError('Benchmark server failed to start')
                        await asyncio.sleep(.05)
                    await run(f'http://127.0.0.1:{sock.getsockname()[1]}')
                finally:
                    server.should_exit = True
                    await task
        finally:
            await db.execute(f'DROP SCHEMA {schema} CASCADE')


async def compare_cache(base):
    if httpx.URL(base).host not in ('localhost', '127.0.0.1', '::1'):
        raise ValueError('Use a local preview')
    async with httpx.AsyncClient(base_url=base, headers={'Accept': 'text/html'}) as client:
        for url in ('/posts/100', '/'):
            print(url, flush=True)
            (await client.get(url)).raise_for_status()
            await measure(client, url, expected_cache='HIT')
            await measure(client, url + '?probe=1', expected_cache='BYPASS')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', metavar='URL', help='Only compare Nginx HIT/BYPASS on a local demo')
    args = parser.parse_args()
    asyncio.run(compare_cache(args.cache) if args.cache else main())
