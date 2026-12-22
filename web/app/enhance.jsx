'use client'

import { useEffect } from 'react'

export default function Enhance() {
  useEffect(() => {
    const motion = matchMedia('(prefers-reduced-motion: reduce)')
    const lean = navigator.connection?.saveData || navigator.deviceMemory <= 2 ||
      navigator.hardwareConcurrency <= 2
    if (lean || motion.matches) return
    let stopped = false
    let frames = 0
    let first
    function sample(now) {
      if (stopped) return
      first ??= now
      if (++frames < 12) requestAnimationFrame(sample)
      else if (now - first < 300) {
        import('./motion').then(({ enable }) => {
          if (!stopped && !motion.matches) enable()
        })
      }
    }
    requestAnimationFrame(sample)
    return () => { stopped = true }
  }, [])
  return null
}
