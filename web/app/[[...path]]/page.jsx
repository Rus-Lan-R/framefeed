import { cookies, headers } from 'next/headers'
import { notFound, redirect } from 'next/navigation'

function SessionButton({ children, source }) {
  const action = source ? `/api/session?source=${source}` : '/api/session'
  return <form action={action} method="post"><button>{children}</button></form>
}

function Follow({ source, user }) {
  if (!user) return <SessionButton source={source.id}>Start a session to follow</SessionButton>
  const action = source.following ? 'unfollow' : 'follow'
  return (
    <form action={`/api/sources/${source.id}/${action}`} method="post">
      <input type="hidden" name="csrf" value={user.csrf} />
      <button className={source.following ? 'secondary' : ''}>
        {source.following ? 'Unfollow' : 'Follow'}
      </button>
    </form>
  )
}

function Composer({ user, categories }) {
  return <details>
    <summary>+ New post</summary>
    <form action="/api/posts" method="post">
      <input type="hidden" name="csrf" value={user.csrf} />
      <label>Title<input name="title" maxLength="100" required /></label>
      <label>Media URL<input type="url" name="url" pattern="https://.+" placeholder="https://" required /></label>
      <label>Format<select name="medium"><option value="photo">Photo</option><option value="video">Video</option></select></label>
      <fieldset>
        <legend>Choose at least one category</legend>
        {categories.map(c => <label key={c.id}><input name="categories" type="checkbox" value={c.id} /> {c.name}</label>)}
      </fieldset>
      <button>Publish</button>
    </form>
  </details>
}

function Card({ post, categories, detail, priority }) {
  const href = `/posts/${post.id}`
  return <article>
    {post.medium === 'video'
      ? <video controls playsInline preload="none" aria-label={post.title} src={post.url} />
      : <a className="image" href={href}>
          <img src={post.url} alt={post.title} loading={priority ? 'eager' : 'lazy'} />
        </a>}
    <div className="meta">
      <a href={`/sources/${post.author_id}`}>{post.author}</a>
      <time dateTime={post.published_at}>{new Date(post.published_at).toLocaleDateString('en-GB',
        { day: 'numeric', month: 'short', timeZone: 'UTC' })}</time>
    </div>
    {!detail && <h2><a href={href}>{post.title}</a></h2>}
    <div className="tags">{categories.filter(c => post.categories.includes(c.id)).map(c =>
      <a key={c.id} href={`/sources/${c.id}`}>{c.name}</a>)}</div>
  </article>
}

function Comments({ items }) {
  return <section>
    <h2>Comments</h2>
    {items === null ? <p>Comments are unavailable. <a href="?retry=1">Try again</a></p>
      : items.length ? items.map((item, i) => <p key={i}>{item}</p>) : <p>No comments yet.</p>}
  </section>
}

export default async function Page({ params, searchParams }) {
  const { path = [] } = await params
  const [type, id] = path
  const personal = type === 'feed'
  const detail = type === 'posts'
  const query = new URLSearchParams()
  if (path.length === 2 && (detail || type === 'sources') && /^[1-9]\d{0,17}$/.test(id)) {
    query.set(detail ? 'post' : 'source', id)
  } else if (personal && path.length === 1) query.set('personal', 'true')
  else if (path.length) notFound()
  const { cursor } = await searchParams
  if (cursor && !detail) query.set('cursor', cursor)

  const token = (await cookies()).get('reader')?.value
  const deadline = Number((await headers()).get('x-render-until')) || Date.now() + 800
  const budget = Math.min(500, Math.max(1, deadline - Date.now() - 100))
  const response = await fetch(`${process.env.API_URL || 'http://localhost:8000'}/api/page?${query}`, {
    cache: 'no-store',
    signal: AbortSignal.timeout(budget),
    headers: token ? { cookie: `reader=${encodeURIComponent(token)}` } : {},
  })
  if (response.status === 401) redirect('/')
  if ([400, 404, 422].includes(response.status)) notFound()
  if (!response.ok) throw new Error('Page unavailable')
  const { user, categories, source, posts, next, comments } = await response.json()
  const title = source?.name ?? (detail ? posts[0].title : personal ? 'My feed' : 'Discover')

  return <>
    <header>
      <a className="brand" href="/"><i />Framefeed</a>
      <nav>
        <a href="/" aria-current={!type ? 'page' : undefined}>Discover</a>
        {user && <a href="/feed" aria-current={personal ? 'page' : undefined}>My feed</a>}
      </nav>
      {user ? <Composer user={user} categories={categories} /> : <SessionButton>Start session</SessionButton>}
    </header>
    <main>
      <div className="heading">
        <div><small>{source?.kind || (detail ? posts[0].medium : personal ? 'Following' : 'Recent work')}</small>
          <h1>{title}</h1></div>
        {source && <Follow user={user} source={source} />}
        {!type && <div className="filters">{categories.map(c => <a key={c.id} href={`/sources/${c.id}`}>{c.name}</a>)}</div>}
      </div>
      <div className={detail ? 'detail' : 'gallery'}>
        {posts.map((post, i) => <Card key={post.id} post={post} categories={categories} detail={detail} priority={i === 0} />)}
        {detail && <Comments items={comments} />}
      </div>
      {!posts.length && <p>{personal ? 'Follow an author or a category to see their posts here.' : 'No posts yet.'} <a href="/">Explore posts</a></p>}
      {next && <a className="more" href={`?cursor=${encodeURIComponent(next)}`}>Older posts ↓</a>}
    </main>
  </>
}
