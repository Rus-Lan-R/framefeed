const colors = {
  'tide.svg': ['#9bd6cf','#fbe1bb','#fff2ce','#5c9288','#2d6667','#15484d'],
  'ridge.svg': ['#8da4bb','#f4c599','#ffdf9a','#9a7083','#5b586d','#263951'],
  'ferry.svg': ['#ed724f','#fbc074','#ffe7ab','#b4513c','#633746','#162f3a'],
}

export async function GET(_, { params }) {
  const { name } = await params
  if (!Object.hasOwn(colors, name)) return new Response(null, { status: 404 })
  const [sky, horizon, sun, back, mid, ink] = colors[name]
  const ridge = name === 'ridge.svg'
  const x = name === 'ferry.svg' ? 390 : 185
  const water = Array.from({ length: 48 }, (_, i) =>
    `<path d="M${(i*137)%600} ${526+i*5}h${20+i%7*15}" stroke="${horizon}" opacity=".32" stroke-width="3"/>`
  ).join('')
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 750">
    <defs>
      <linearGradient id="s" x2="0" y2="1"><stop stop-color="${sky}"/><stop offset="1" stop-color="${horizon}"/></linearGradient>
      <filter id="paper"><feTurbulence baseFrequency=".45" numOctaves="3" stitchTiles="stitch"/></filter>
    </defs>
    <rect width="600" height="750" fill="url(#s)"/>
    <circle cx="${x}" cy="${ridge ? 244 : 340}" r="119" fill="${sun}"/>
    <path fill="${back}" d="${ridge ? 'M0 450L111 329 159 360 352 160 482 299 535 254 600 312V750H0Z' :
      'M0 420Q92 327 201 435T480 410L600 333V750H0Z'}"/>
    <path fill="${mid}" d="M0 370L128 454 188 431 321 511 482 447 600 477V750H0Z"/>
    ${ridge ? '<path fill="#ffead3" d="M352 160l-86 89 56-30 9 14 27-34 50 21z"/>' :
      `<rect y="515" width="600" height="235" fill="${mid}"/>${water}`}
    <path fill="${ink}" d="${ridge ? 'M0 471L210 620 323 579 600 412V750H0Z' :
      'M0 399L75 455 103 517 149 533 0 546ZM600 571L400 663 334 674 172 750H600Z'}"/>
    ${name === 'ferry.svg' ? `<path fill="${ink}" d="M185 564h103l-17 14h-77zM201 546h56v14h-56zM217 529h6v19h-6z"/>` : ''}
    <rect width="600" height="750" filter="url(#paper)" opacity=".13"/>
  </svg>`
  return new Response(svg, { headers: { 'Content-Type': 'image/svg+xml', 'Cache-Control': 'public, max-age=86400' } })
}
