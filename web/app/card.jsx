import NextLink from 'next/link'

export function Link(props) {
  return <NextLink {...props} prefetch={false} />
}

const date = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', timeZone: 'UTC' })

export function Card({ post, categories, detail, priority }) {
  const href = `/posts/${post.id}`
  const video = post.medium === 'video'
  const thumb = !detail && post.preview
  return <article>
    {video && (detail || !thumb)
      ? <video controls playsInline preload="none" poster={post.preview || undefined} aria-label={post.title} src={post.url} />
      : <Link className="image" href={href}>
          <img src={thumb || post.url} alt={post.title} loading={priority ? 'eager' : 'lazy'}
            decoding="async" fetchPriority={priority ? 'high' : 'auto'} />
          {video && <span className="play">Video</span>}
        </Link>}
    <div className="meta">
      <Link className="byline" href={`/sources/${post.author_id}`}>
        {post.avatar && <img alt="" loading="lazy" src={post.avatar} width="28" height="28" />}
        {post.author}
      </Link>
      <time dateTime={post.published_at}>{date.format(new Date(post.published_at))}</time>
    </div>
    {!detail && <h2><Link href={href}>{post.title}</Link></h2>}
    <div className="tags">{categories.filter(c => post.categories.includes(c.id)).map(c =>
      <Link key={c.id} href={`/sources/${c.id}`}>{c.name}</Link>)}</div>
    {detail && post.credit && <a className="credit" href={post.credit}>
      {video ? 'Original video on Pexels' : 'Original photo on Unsplash'} ↗
    </a>}
  </article>
}
