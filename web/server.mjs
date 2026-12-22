import { createServer } from 'node:http'
import next from 'next'

const app = next({ dev: false })
await app.prepare()
const render = app.getRequestHandler()

createServer((req, res) => {
  const page = /^\/(?:feed|(?:posts|sources)\/\d+)?(?:\?|$)/.test(req.url)
  if (page) {
    req.headers['x-render-until'] = String(Date.now() + 800)
    const deadline = setTimeout(() => {
      if (res.headersSent) return res.destroy()
      res.writeHead(503, { 'Cache-Control': 'no-store', 'Retry-After': '2' })
      res.end('Page temporarily unavailable. Please reload.')
    }, 800)
    res.once('close', () => clearTimeout(deadline))
    res.once('finish', () => clearTimeout(deadline))
  }
  render(req, res).catch(() => {
    if (!res.headersSent) res.writeHead(503)
    res.end()
  })
}).listen(Number(process.env.PORT || 3000), process.env.HOST || '0.0.0.0')
