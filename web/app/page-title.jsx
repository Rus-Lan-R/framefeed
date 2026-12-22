'use client'

import { useServerInsertedHTML } from 'next/navigation'
import { useLayoutEffect, useRef } from 'react'

export default function PageTitle({ title }) {
  // Emit one title across streamed chunks. Keep it in place when Next replaces the route metadata.
  const inserted = useRef(false)
  useServerInsertedHTML(() => {
    if (inserted.current) return null
    inserted.current = true
    return <title>{title}</title>
  })
  useLayoutEffect(() => {
    if (document.title !== title) document.title = title
  }, [title])
  return null
}
