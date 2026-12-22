import NextLink from 'next/link'
import VideoPreview from './video-preview'

export function Link(props) {
  return <NextLink {...props} prefetch={false} />
}

const date = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', timeZone: 'UTC' })

function Media({ post, detail, priority, active }) {
  const video = post.medium === 'video'
  if (video && detail) {
    return <video controls playsInline preload="none" poster={post.preview || undefined}
      aria-label={post.title} src={post.url} />
  }

  const image = video ? post.preview : (detail ? post.url : post.preview || post.url)
  const cover = <Link className="image" href={`/posts/${post.id}`} aria-label={post.title}>
    {image && <img src={image} alt={post.title} loading={priority ? 'eager' : 'lazy'}
      decoding="async" fetchPriority={priority ? 'high' : 'auto'} />}
    {video && <span className="play">Video</span>}
  </Link>
  if (!video) return cover
  return <div className="video-card" data-preview={post.id}>
    {cover}
    {active && <VideoPreview post={post} />}
  </div>
}

export function Card({ post, categories, detail, priority, active }) {
  return <article>
    <Media post={post} detail={detail} priority={priority} active={active} />
    <div className="meta">
      <Link className="byline" href={`/sources/${post.author_id}`}>
        {post.avatar && <img alt="" loading="lazy" src={post.avatar} width="28" height="28" />}
        {post.author}
      </Link>
      <time dateTime={post.published_at}>{date.format(new Date(post.published_at))}</time>
    </div>
    {!detail && <h2><Link href={`/posts/${post.id}`}>{post.title}</Link></h2>}
    <div className="tags">{categories.filter(c => post.categories.includes(c.id)).map(c =>
      <Link key={c.id} href={`/sources/${c.id}`}>{c.name}</Link>)}</div>
    {detail && post.credit && <a className="credit" href={post.credit}>
      {post.medium === 'video' ? 'Original video on Pexels' : 'Original photo on Unsplash'} ↗
    </a>}
  </article>
}
