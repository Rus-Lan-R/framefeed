import { cookies, headers } from 'next/headers'
import { cache } from 'react'
import { notFound, redirect } from 'next/navigation'

import ActionForm from '../action-form'
import { Card, Link } from '../card'
import Gallery from '../gallery'
import PageTitle from '../page-title'
import { absolute, api } from '../site'

function SessionButton({ source }) {
  const action = source ? `/api/session?source=${source}` : '/api/session'
  return <ActionForm action={action} label={source ? 'Sign in to follow' : 'Start session'} />
}

function Follow({ source, user }) {
  if (!user) return <SessionButton source={source.id} />
  const action = source.following ? 'unfollow' : 'follow'
  return (
    <ActionForm action={`/api/sources/${source.id}/${action}`}
      label={source.following ? 'Unfollow' : 'Follow'} secondary={source.following}>
      <input type="hidden" name="csrf" value={user.csrf} />
    </ActionForm>
  )
}

function Composer({ user, categories }) {
  return <>
    <button type="button" className="new-post" popoverTarget="composer">+ New post</button>
    <div id="composer" popover="auto" role="dialog" aria-labelledby="composer-title">
      <div className="composer-heading">
        <h2 id="composer-title">New post</h2>
        <button type="button" popoverTarget="composer" popoverTargetAction="hide" aria-label="Close">
          <svg width="18" height="18" viewBox="0 0 18 18" fill="none" aria-hidden="true">
            <path d="m4 4 10 10M14 4 4 14" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
          </svg>
        </button>
      </div>
      <ActionForm action="/api/posts" label="Publish" navigate>
        <input type="hidden" name="csrf" value={user.csrf} />
        <label>Title<input name="title" maxLength="100" placeholder="Give your post a title" required /></label>
        <label>Media URL<input type="url" name="url" pattern="https://.+" placeholder="https://" required /></label>
        <label>Format
          <span className="format">
            <select name="medium">
              <option value="photo">Photo</option>
              <option value="video">Video</option>
            </select>
          </span>
        </label>
        <fieldset>
          <legend>Categories <span>Choose at least one</span></legend>
          <div className="category-options">
            {categories.map(c => <label key={c.id}>
              <input name="categories" type="checkbox" value={c.id} />
              <span>{c.name}</span>
            </label>)}
          </div>
        </fieldset>
      </ActionForm>
    </div>
  </>
}

function Comments({ items }) {
  return <section>
    <h2>Comments</h2>
    {items === null ? <p>Comments are unavailable. <Link href="?retry=1">Try again</Link></p>
      : items.length ? items.map((item, i) => <p key={i}>{item}</p>) : <p>No comments yet.</p>}
  </section>
}

const load = cache(async (pathname, cursor) => {
  const path = pathname.split('/').slice(1).filter(Boolean)
  const [type, id] = path
  const personal = type === 'feed'
  const detail = type === 'posts'
  const query = new URLSearchParams()
  if (path.length === 2 && (detail || type === 'sources') && /^[1-9]\d{0,17}$/.test(id)) {
    query.set(detail ? 'post' : 'source', id)
  } else if (personal && path.length === 1) query.set('personal', 'true')
  else if (path.length) notFound()
  if (cursor && !detail) query.set('cursor', cursor)

  const token = (await cookies()).get('reader')?.value
  const deadline = Number((await headers()).get('x-render-until')) || Date.now() + 800
  const budget = Math.min(500, Math.max(1, deadline - Date.now() - 100))
  const response = await fetch(`${api}/api/page?${query}`, {
    cache: 'no-store',
    signal: AbortSignal.timeout(budget),
    headers: token ? { cookie: `reader=${encodeURIComponent(token)}` } : {},
  })
  if (response.status === 401) redirect('/')
  if ([400, 404, 422].includes(response.status)) notFound()
  if (!response.ok) throw new Error('Page unavailable')
  const data = await response.json()
  const { source, posts } = data
  const title = source?.name ?? (detail ? posts[0].title : personal ? 'My feed' : 'Discover')

  query.delete('cursor')
  const pageTitle = source || detail ? `${title} · Framefeed` : 'Framefeed'
  return { ...data, path: pathname, type, personal, detail, title, pageTitle, cursor, query: query.toString() }
})

async function readPage({ params, searchParams }) {
  const { path = [] } = await params
  const { cursor } = await searchParams
  return load('/' + path.join('/'), cursor)
}

export async function generateMetadata(props) {
  const { title, pageTitle, path, personal, detail, source, posts, cursor } = await readPage(props)
  if (personal) return { robots: { index: false, follow: false } }
  const first = posts[0]
  const description = detail
    ? `${title}, a ${first.medium} shared by ${first.author}. See the post and discussion on Framefeed.`
    : source ? `Browse photos and videos ${source.kind === 'author' ? 'shared by' : 'in'} ${title} on Framefeed.`
    : 'Discover new photography and short films from the coast, mountains, forests and cities. Follow the people and places you love.'
  const url = absolute(path + (cursor ? '?cursor=' + encodeURIComponent(cursor) : ''))
  const image = first?.medium === 'video' ? first.preview : first?.url
  const images = image ? [absolute(image)] : []
  return {
    description, alternates: { canonical: url },
    openGraph: { title: pageTitle, description, url, siteName: 'Framefeed', type: 'website', images },
    twitter: { card: 'summary_large_image', title: pageTitle, description, images },
  }
}

export default async function Page(props) {
  const { user, categories, source, posts, next, comments, type, detail, personal, title, pageTitle, query, path, cursor } = await readPage(props)
  const post = posts[0]
  const schema = detail ? {
    '@context': 'https://schema.org', '@type': 'SocialMediaPosting',
    headline: post.title, url: absolute(path), datePublished: post.published_at,
    author: { '@type': 'Person', name: post.author, url: absolute('/sources/' + post.author_id) },
    image: post.medium === 'photo' ? absolute(post.url) : post.preview && absolute(post.preview),
    isBasedOn: post.credit || undefined,
  } : null

  return <>
    <PageTitle title={pageTitle} />
    {schema && <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(schema).replace(/</g, '\\u003c') }} />}
    <header>
      <Link className="brand" href="/"><i />Framefeed</Link>
      <nav>
        <Link href="/" aria-current={!type ? 'page' : undefined}>Discover</Link>
        {user && <Link href="/feed" aria-current={personal ? 'page' : undefined}>My feed</Link>}
      </nav>
      {user ? <Composer user={user} categories={categories} /> : <SessionButton />}
    </header>
    <main>
      <div className="heading">
        <div><small>{source?.kind || (detail ? posts[0].medium : personal ? 'Following' : 'Recent work')}</small>
          <h1>{source?.avatar && <img className="profile" src={source.avatar} alt="" />}{title}</h1></div>
        {source && <Follow user={user} source={source} />}
        {!type && <div className="filters">{categories.map(c => <Link key={c.id} href={`/sources/${c.id}`}>{c.name}</Link>)}</div>}
      </div>
      {detail ? <div className="detail">
        <Card post={post} categories={categories} detail priority />
        <Comments items={comments} />
      </div> : <Gallery key={`${path}:${cursor || ''}:${next || ''}`} path={path} initial={posts}
        next={next} categories={categories} query={query} reader={personal ? user.id : null} />}
      {!posts.length && <p>{personal ? 'Follow an author or a category to see their posts here.' : 'No posts yet.'} <Link href="/">Explore posts</Link></p>}
    </main>
  </>
}
