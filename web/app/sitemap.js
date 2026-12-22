import { absolute, api } from './site'

export const dynamic = 'force-dynamic'

export default async function sitemap() {
  const response = await fetch(`${api}/api/sitemap`, { next: { revalidate: 300 }, signal: AbortSignal.timeout(700) })
  if (!response.ok) throw new Error('Sitemap unavailable')
  const paths = await response.json()
  return ['/', ...paths].map(path => ({ url: absolute(path) }))
}
