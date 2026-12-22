import { mkdir, readFile, readdir, rename, stat } from 'node:fs/promises'
import path from 'node:path'
import sharp from 'sharp'
import config from './next.config.mjs'

const root = path.resolve('public/stock')
const widths = config.images.deviceSizes
const manifest = process.argv[2]
const names = manifest
  ? (await readFile(manifest, 'utf8')).trim().split(/\r?\n/)
  : (await readdir(root)).filter(name => /^\d+-(?:[a-f0-9]+|cover)\.webp$/.test(name))

sharp.concurrency(1)
sharp.cache(false)
for (const width of widths) {
  await mkdir(path.join(root, 'sizes', String(width)), { recursive: true })
}

let count = 0
for (const name of new Set(names)) {
  if (!/^\d+-(?:[a-f0-9]+|cover)\.webp$/.test(name)) throw Error('Invalid cover name')
  const source = path.join(root, name)
  const data = await readFile(source)
  const { width } = await sharp(data).metadata()
  if (width <= 96) continue // Avatar
  const original = await stat(source)
  for (const size of widths) {
    const output = path.join(root, 'sizes', String(size), name)
    const existing = await stat(output).catch(error => {
      if (error.code !== 'ENOENT') throw error
    })
    if (existing?.size && existing.mtimeMs >= original.mtimeMs) continue
    await sharp(data)
      .resize(size, size * 5 / 4, { fit: 'cover' })
      .webp({ quality: size > 720 ? 74 : 70, effort: 2 })
      .toFile(output + '.tmp')
    await rename(output + '.tmp', output)
  }
  if (++count % 25 === 0) console.log('Covers ready:', count)
}
console.log('Processed', count, 'covers at', widths.length, 'widths')
