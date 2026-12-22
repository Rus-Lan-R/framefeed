'use client'

import { memo, useEffect, useRef, useState } from 'react'
import { Card, Link } from './card'
import { useActiveVideo } from './video-preview'

const FeedCard = memo(Card)

// Restore the full grid before the browser restores scroll on Back.
const recent = new Map()

export function clearPersonalPages() {
  for (const key of recent.keys()) {
    if (key.startsWith('/feed:')) recent.delete(key)
  }
}

export default function Gallery({ initial, next, categories, query, path, reader }) {
  const key = `${path}:${reader || ''}:${next}`
  const [extra, setExtra] = useState(() => recent.get(key))
  const posts = extra ? initial.concat(extra.posts) : initial
  const cursor = extra ? extra.next : next
  const [status, setStatus] = useState('idle')
  const marker = useRef(null)
  const gallery = useRef(null)
  const active = useActiveVideo(gallery, posts.length)

  useEffect(() => {
    if (!cursor || !('IntersectionObserver' in window) || navigator.connection?.saveData) return
    const lean = navigator.deviceMemory <= 2 || navigator.hardwareConcurrency <= 2
    if (posts.length >= (lean ? 40 : 100)) return

    const controller = new AbortController()
    const observer = new IntersectionObserver(async ([entry]) => {
      if (!entry.isIntersecting) return
      observer.disconnect()
      setStatus('loading')
      const params = new URLSearchParams(query)
      params.set('cursor', cursor)
      try {
        const response = await fetch(`/api/page?${params}`, { signal: controller.signal })
        if (!response.ok) throw new Error('Could not load posts')
        const page = await response.json()
        if (controller.signal.aborted) return
        const loaded = { posts: [...(extra?.posts || []), ...page.posts], next: page.next }
        recent.delete(key)
        recent.set(key, loaded)
        if (recent.size > 3) recent.delete(recent.keys().next().value)
        setExtra(loaded)
        setStatus('idle')
      } catch {
        if (!controller.signal.aborted) setStatus('error')
      }
    }, { rootMargin: lean ? '150px' : '600px' })
    observer.observe(marker.current)
    return () => {
      controller.abort()
      observer.disconnect()
    }
  }, [cursor, extra, key, posts.length, query])

  return <>
    <div className="gallery" ref={gallery}>
      {posts.map((post, i) => <FeedCard key={post.id} post={post} categories={categories}
        priority={i === 0} active={String(post.id) === active} />)}
    </div>
    {cursor && <div className="pager" ref={marker}>
      <span role="status">{status === 'loading' ? 'Loading more posts…' :
        status === 'error' ? 'Automatic loading paused.' : ''}</span>
      <Link className="more" href={`${path}?cursor=${encodeURIComponent(cursor)}`}>Older posts ↓</Link>
    </div>}
  </>
}
