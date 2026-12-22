'use client'

import { useEffect, useRef, useState } from 'react'
import { Card, Link } from './card'

export default function Gallery({ initial, next, categories, query, path }) {
  const [posts, setPosts] = useState(initial)
  const [cursor, setCursor] = useState(next)
  const [status, setStatus] = useState('idle')
  const marker = useRef(null)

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
        setPosts(current => current.concat(page.posts))
        setCursor(page.next)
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
  }, [cursor, posts.length, query])

  return <>
    <div className="gallery">
      {posts.map((post, i) => <Card key={post.id} post={post} categories={categories} priority={i === 0} />)}
    </div>
    {cursor && <div className="pager" ref={marker}>
      <span role="status">{status === 'loading' ? 'Loading more posts…' :
        status === 'error' ? 'Automatic loading paused.' : ''}</span>
      <Link className="more" href={`${path}?cursor=${encodeURIComponent(cursor)}`}>Older posts ↓</Link>
    </div>}
  </>
}
