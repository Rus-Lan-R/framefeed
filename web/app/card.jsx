import { getImageProps } from 'next/image'
import NextLink from 'next/link'
import VideoPreview from './video-preview'

export function Link(props) {
  return <NextLink {...props} prefetch={false} />
}

const date = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', timeZone: 'UTC' })

// Match the grid gaps, body padding and maximum width in style.css.
const gallerySizes = '(max-width: 580px) 90vw, (max-width: 860px) 44vw, calc((min(100vw, 1560px) - 14vw) / 3)'
const detailSizes = '(max-width: 860px) 90vw, calc((min(100vw, 1560px) - 15vw) * 7 / 11)'

function resizeOnCdn({ src, width }) {
  const url = new URL(src)
  url.searchParams.set('w', width)
  url.searchParams.set('h', width * 5 / 4)
  url.searchParams.set('fit', 'crop')
  url.searchParams.set('fm', 'webp')
  return url.href
}

function resizedCover({ src, width }) {
  return src.replace('/stock/', `/stock/sizes/${width}/`)
}

const stockLoader = process.env.NEXT_PUBLIC_STATIC_COVERS === '1' ? resizedCover : undefined

function Cover({ post, detail, priority, eager }) {
  const video = post.medium === 'video'
  const original = video ? post.preview : post.url
  if (!original) return null

  const local = original.startsWith('/stock/')
  const src = local && video ? original.replace(/\.jpg$/, '-cover.webp') : original
  const cdn = src.startsWith('https://images.unsplash.com/') || src.startsWith('https://images.pexels.com/')
  const sizes = detail ? detailSizes : gallerySizes
  const fallback = detail ? original : post.preview || original
  // Only resize curated media. User URLs can be signed or point to another host.
  const responsive = post.credit && (local || cdn)
  const source = responsive && getImageProps({
    src, alt: post.title, width: 960, height: 1200, sizes,
    loader: cdn ? resizeOnCdn : stockLoader,
  }).props

  return <picture>
    {source && <source type="image/webp" sizes={sizes} srcSet={source.srcSet} />}
    <img src={fallback} alt={post.title} width="540" height="675"
      loading={priority || eager ? 'eager' : 'lazy'} decoding="async" fetchPriority={priority ? 'high' : 'auto'} />
  </picture>
}

function Media({ post, detail, priority, eager, active }) {
  const video = post.medium === 'video'
  if (video && detail) {
    return <video controls playsInline preload="none" poster={post.preview || undefined}
      aria-label={post.title} src={post.url} />
  }

  const cover = <Link className="image" href={`/posts/${post.id}`} aria-label={post.title}>
    <Cover post={post} detail={detail} priority={priority} eager={eager} />
    {video && <span className="play">Video</span>}
  </Link>
  if (!video) return cover
  return <div className="video-card" data-preview={post.id}>
    {cover}
    {active && <VideoPreview post={post} />}
  </div>
}

export function Card({ post, categories, detail, priority, eager, active }) {
  return <article>
    <Media post={post} detail={detail} priority={priority} eager={eager} active={active} />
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
