import { absolute } from './site'

export const dynamic = 'force-dynamic'

export default function robots() {
  return {
    rules: { userAgent: '*', allow: '/', disallow: ['/api/'] },
    sitemap: absolute('/sitemap.xml'),
  }
}
