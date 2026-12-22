export const site = new URL(process.env.SITE_URL || 'http://localhost:8080')
export const api = process.env.API_URL || 'http://localhost:8000'
export const absolute = path => new URL(path, site).href
