import { cookies, headers } from 'next/headers'
import NextLink from 'next/link'
import { notFound, redirect } from 'next/navigation'

function Link(props) {
  return <NextLink {...props} prefetch={false} />
}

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
      : <Link className="image" href={href}>
          <img src={post.url} alt={post.title} loading={priority ? 'eager' : 'lazy'} />
        </Link>}
    <div className="meta">
      <Link href={`/sources/${post.author_id}`}>{post.author}</Link>
      <time dateTime={post.published_at}>{new Date(post.published_at).toLocaleDateString('en-GB',
        { day: 'numeric', month: 'short', timeZone: 'UTC' })}</time>
    </div>
    {!detail && <h2><Link href={href}>{post.title}</Link></h2>}
    <div className="tags">{categories.filter(c => post.categories.includes(c.id)).map(c =>
      <Link key={c.id} href={`/sources/${c.id}`}>{c.name}</Link>)}</div>
  </article>
}

function Comments({ items }) {
  return <section>
    <h2>Comments</h2>
    {items === null ? <p>Comments are unavailable. <Link href="?retry=1">Try again</Link></p>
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
      <Link className="brand" href="/"><i />Framefeed</Link>
      <nav>
        <Link href="/" aria-current={!type ? 'page' : undefined}>Discover</Link>
        {user && <Link href="/feed" aria-current={personal ? 'page' : undefined}>My feed</Link>}
      </nav>
      {user ? <Composer user={user} categories={categories} /> : <SessionButton>Start session</SessionButton>}
    </header>
    <main>
      <div className="heading">
        <div><small>{source?.kind || (detail ? posts[0].medium : personal ? 'Following' : 'Recent work')}</small>
          <h1>{title}</h1></div>
        {source && <Follow user={user} source={source} />}
        {!type && <div className="filters">{categories.map(c => <Link key={c.id} href={`/sources/${c.id}`}>{c.name}</Link>)}</div>}
      </div>
      <div className={detail ? 'detail' : 'gallery'}>
        {posts.map((post, i) => <Card key={post.id} post={post} categories={categories} detail={detail} priority={i === 0} />)}
        {detail && <Comments items={comments} />}
      </div>
      {!posts.length && <p>{personal ? 'Follow an author or a category to see their posts here.' : 'No posts yet.'} <Link href="/">Explore posts</Link></p>}
      {next && <Link className="more" href={`?cursor=${encodeURIComponent(next)}`}>Older posts ↓</Link>}
    </main>
  </>
}
