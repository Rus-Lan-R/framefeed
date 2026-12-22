'use client'

import { useState, useTransition } from 'react'
import { useRouter } from 'next/navigation'

import { clearPersonalPages } from './gallery'

// Keep the native POST and redirect available before hydration and without JS.
export default function ActionForm({ action, children, label, secondary, navigate }) {
  const router = useRouter()
  const [pending, startTransition] = useTransition()
  const [error, setError] = useState('')

  function submit(event) {
    event.preventDefault()
    if (pending) return
    const body = new FormData(event.currentTarget)
    setError('')
    startTransition(async () => {
      try {
        const response = await fetch(action, {
          method: 'POST', body, headers: { Accept: 'application/json' }, redirect: 'error',
        })
        if (response.status === 401 || response.status === 403) {
          setError('Session expired. Reload this page to continue.')
          return
        }
        if (response.status === 422) {
          setError('Check the title, HTTPS media URL and categories.')
          return
        }
        if (!response.ok) throw new Error()
        clearPersonalPages()
        if (navigate) {
          const { location } = await response.json()
          router.push(location)
        } else {
          router.refresh()
        }
      } catch {
        setError('Could not confirm the change. Check your connection and try again.')
      }
    })
  }

  return <form action={action} method="post" onSubmit={submit} aria-busy={pending}>
    {children}
    <button disabled={pending} className={secondary ? 'secondary' : undefined}>{label}</button>
    {error && <span role="alert">{error}</span>}
  </form>
}
