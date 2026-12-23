# Framefeed

[Open the live demo](https://framefeed.warnify.org/) · [Browse a photo](https://framefeed.warnify.org/posts/100) · [Watch a video](https://framefeed.warnify.org/posts/2008)

Framefeed is a photo and video feed built with Next.js, FastAPI and PostgreSQL. Follow an author and two of their categories, and a post that matches all three appears once in **My feed**.

## Run locally

You need Git, Docker with Compose v2 or later, and OpenSSL for the password command. Run these commands in a macOS or Linux shell.

```sh
(umask 022 && git clone https://github.com/Rus-Lan-R/framefeed.git)
cd framefeed
test -f .env || (umask 077 && printf 'POSTGRES_PASSWORD=%s\n' "$(openssl rand -hex 24)" > .env)
docker compose up -d --build
```

Open [http://localhost:8080](http://localhost:8080) once the services are ready. Use `localhost` consistently. The API checks the browser origin when you start a session.

On first start the API creates the tables and seeds 500 posts. The default setup loads media from Unsplash and Pexels, so you need internet access to see the photos and videos.

| Task | Command |
| --- | --- |
| Check service status | `docker compose ps` |
| Inspect startup errors | `docker compose logs --tail=60 api web nginx` |
| Rebuild after editing code | `docker compose up -d --build` |
| Stop and keep the database | `docker compose down` |

The clone command keeps the source readable by the non-root users in the containers. The password command creates a private `.env` file. Keep it for later runs because PostgreSQL sets its password when it initializes the database volume.

## Try it

1. Click **Start session** to create a temporary reader. The session lasts 24 hours.
2. Follow [Maya Cole](http://localhost:8080/sources/1) and [Coast](http://localhost:8080/sources/3). Open **My feed**. Posts that match both sources appear once.
3. Unfollow Maya. Her Coast posts stay in your feed because you still follow the category.
4. Click **+ New post**, enter a title and a direct HTTPS link to a photo or video, select at least one category and publish. The demo stores the URL. It does not upload the file.

## How it works

```mermaid
flowchart LR
    Browser --> Nginx
    Nginx -->|Page cache miss| Next[Next.js App Router]
    Nginx -->|API requests| API[FastAPI]
    Next -->|Page data| API
    API --> PostgreSQL
    API -->|Post pages only| Comments[Comments service]
```

Only Nginx publishes a host port. The browser uses the same origin for pages and form submissions. Next.js renders the first page on the server. The browser requests subsequent pages from `GET /api/page` with a cursor.

### Publishing and reading

[The schema](api/schema.sql) treats authors and categories as sources. [Publishing](api/feed.py) writes one post and one `source_posts` row for the author and each distinct category in a single transaction. Publishing cost depends on the number of categories, regardless of the author's follower count.

When you open **My feed**, FastAPI reads your `follows` and builds the timeline on demand. PostgreSQL takes up to 21 recent entries per source with a `LATERAL` query, removes duplicates and sorts by `(published_at, id)` descending. The API returns 20 posts and uses the extra row to decide whether to send a cursor. The cursor points to the last displayed post, so new publications do not shift older pages.

This keeps writes small. A reader following thousands of sources makes the merge more expensive. The first place to measure is the number of rows read per page.

### Rendering and media

- [Nginx](nginx.conf) caches anonymous HTML for the home page, posts and sources for 20 seconds. Cookies, authorization, query strings, React Server Component requests and router prefetches bypass the shared HTML cache. **My feed** is private.
- [The gallery](web/app/gallery.jsx) requests the next page before the reader reaches the bottom. With JavaScript disabled or Data Saver enabled, **Older posts** provides manual navigation.
- [Responsive covers](web/app/card.jsx) use `picture`, `srcset` and `sizes`. The hosted demo serves prebuilt WebP files at eight widths. [Video previews](web/app/video-preview.jsx) play one muted clip at a time and respect reduced motion and Data Saver.
- [Follow forms](web/app/action-form.jsx) work before React loads. The browser submits a native POST and follows a 303 redirect back to the profile. After hydration, React submits the same form and refreshes the page data in place. A unique subscription key makes repeated follows safe.

### Slow dependencies

[FastAPI](api/main.py) fetches comments in parallel with the post and author. It allows 200 ms for comments, 300 ms for database work and 400 ms overall. If comments time out, the post still renders with a **Try again** link. The server makes no automatic retry.

Next.js allows up to 500 ms for the API request within an [800 ms render budget](web/server.mjs). Nginx allows 1 second between upstream reads for HTML. If rendering times out before headers are sent, the browser gets a temporary 503 response with `Retry-After: 2`.

## Check the behavior

Run the API tests against the local Compose stack. They create and remove temporary PostgreSQL schemas.

```sh
docker compose exec -T api python -m unittest -v test_feed
```

To simulate a three-second comments delay, run the following command and open [post 100 with the cache bypassed](http://localhost:8080/posts/100?retry=1). The photo should load while the comments show a retry link.

```sh
COMMENT_DELAY=3 docker compose up -d --no-deps comments
```

Restore normal responses and refresh the same page.

```sh
docker compose up -d --no-deps comments
```

To check the guest cache, run this command twice. The second response should include `X-Cache: HIT`.

```sh
curl -sS -D - -o /dev/null http://localhost:8080/posts/100
```

The [browser tests](tests/) use Python, Playwright and an installed copy of Google Chrome. Run them against the seeded local app. The subscription test disables JavaScript, then repeats the flow with scripts delayed by seven seconds.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install playwright
.venv/bin/python tests/subscriptions.py
```
