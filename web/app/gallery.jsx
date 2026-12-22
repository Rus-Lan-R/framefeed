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
  const [status, setStatus] = useState('manual')
  const [retry, setRetry] = useState(0)
  const marker = useRef(null)
  const gallery = useRef(null)
  const active = useActiveVideo(gallery, posts.length)

  useEffect(() => {
    if (!cursor) return
    if (!('IntersectionObserver' in window) || navigator.connection?.saveData) {
      setStatus('manual')
      return
    }
    // Leave room for an incomplete last row and for the next covers to load.
    const lean = navigator.deviceMemory <= 2 || navigator.hardwareConcurrency <= 2
    const ahead = Math.ceil(lean ? Math.max(900, window.innerHeight * 1.25) : Math.max(1200, window.innerHeight * 2))

    setStatus('ready')
    const controller = new AbortController()
    const observer = new IntersectionObserver(async entries => {
      if (controller.signal.aborted || !entries.some(entry => entry.isIntersecting)) return
      // Re-arm only after the new cursor and grid have committed.
      observer.disconnect()
      setStatus('loading')
      const params = new URLSearchParams(query)
      params.set('cursor', cursor)
      const timeout = setTimeout(() => {
        controller.abort()
        setStatus('error')
      }, 10000)
      try {
        const response = await fetch(`/api/page?${params}`, { signal: controller.signal })
        if (!response.ok) throw new Error('Could not load posts')
        const page = await response.json()
        if (controller.signal.aborted || !gallery.current) return
        if (page.next === cursor) throw new Error('Feed cursor did not advance')
        // Warm just one row of covers, without starting offscreen videos.
        const columns = getComputedStyle(gallery.current).gridTemplateColumns.split(' ').length
        const loaded = { posts: [...(extra?.posts || []), ...page.posts], next: page.next }
        recent.delete(key)
        recent.set(key, loaded)
        if (recent.size > 3) recent.delete(recent.keys().next().value)
        setExtra({ ...loaded, firstRow: page.posts.slice(0, columns) })
        setStatus('ready')
      } catch {
        if (!controller.signal.aborted) setStatus('error')
      } finally {
        clearTimeout(timeout)
      }
    }, { rootMargin: `0px 0px ${ahead}px 0px` })
    observer.observe(marker.current)
    return () => {
      controller.abort()
      observer.disconnect()
    }
  }, [cursor, extra, key, query, retry])

  return <>
    <div className="gallery" ref={gallery} aria-busy={status === 'loading'}>
      {posts.map((post, i) => <FeedCard key={post.id} post={post} categories={categories}
        priority={i === 0} eager={!!extra?.firstRow?.includes(post)} active={String(post.id) === active} />)}
    </div>
    {cursor && <div className="pager" ref={marker}>
      {status === 'manual' && <Link className="more" href={`${path}?cursor=${encodeURIComponent(cursor)}`}>Older posts ↓</Link>}
      {status === 'error' && <>
        <span role="alert">Couldn’t load more posts.</span>
        <button type="button" onClick={() => setRetry(n => n + 1)}>Try again</button>
      </>}
    </div>}
  </>
}
