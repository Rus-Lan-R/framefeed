'use client'

import { useEffect, useRef, useState } from 'react'

export function useActiveVideo(gallery, count) {
  const observer = useRef(null)
  const [active, setActive] = useState(null)

  useEffect(() => {
    if (!('IntersectionObserver' in window)) return
    const motion = window.matchMedia('(prefers-reduced-motion: reduce)')
    const connection = navigator.connection
    const visible = new Set()

    function update() {
      const disabled = document.hidden || motion.matches || connection?.saveData
      // Keep the first eligible card playing while others enter the viewport.
      setActive(disabled ? null : visible.values().next().value ?? null)
    }

    observer.current = new IntersectionObserver(entries => {
      for (const { target, intersectionRatio } of entries) {
        const id = target.dataset.preview
        if (intersectionRatio >= 0.6) visible.add(id)
        else visible.delete(id)
      }
      update()
    }, { threshold: 0.6 })
    document.addEventListener('visibilitychange', update)
    motion.addEventListener('change', update)
    connection?.addEventListener?.('change', update)

    return () => {
      observer.current.disconnect()
      document.removeEventListener('visibilitychange', update)
      motion.removeEventListener('change', update)
      connection?.removeEventListener?.('change', update)
    }
  }, [])

  useEffect(() => {
    // observe() is idempotent for cards already in the gallery.
    gallery.current.querySelectorAll('[data-preview]').forEach(card => observer.current?.observe(card))
  }, [gallery, count])

  return active
}

export default function VideoPreview({ post }) {
  const ref = useRef(null)
  const [state, setState] = useState('poster')
  const playing = state === 'playing'
  const action = playing ? 'Pause' : 'Play'

  useEffect(() => {
    const video = ref.current
    // Skip cards that only pass through while scrolling.
    const timer = setTimeout(() => {
      video.muted = true
      video.src = post.url
      video.play().catch(() => setState('poster'))
    }, 150)
    return () => {
      clearTimeout(timer)
      video.pause()
      video.removeAttribute('src')
      video.load()
    }
  }, [post.url])

  function toggle() {
    const video = ref.current
    if (video.paused) video.play().catch(() => setState('poster'))
    else video.pause()
  }

  return <>
    <video ref={ref} muted loop playsInline preload="none" aria-hidden="true"
      className={state === 'poster' ? 'preview' : 'preview visible'}
      onPlaying={() => setState('playing')} onError={() => setState('poster')}
      onPause={() => setState(current => current === 'playing' ? 'paused' : current)} />
    {state !== 'poster' && <button type="button" className="play" onClick={toggle}
      data-playing={playing} aria-label={`${action} preview of ${post.title}`}>
      {action}
    </button>}
  </>
}
