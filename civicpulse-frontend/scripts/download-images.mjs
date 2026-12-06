// Downloads openly licensed photos for each complaint category from Wikimedia Commons.
// Only CC0 / Public Domain / CC BY / CC BY-SA images are kept (no NonCommercial or NoDerivatives).
// Author, licence and source are saved to public/images/real/credits.json for attribution.
// Run on a computer with internet:  npm run download-images   then   npm run assign-images
//
// You can also add your own photos: put JPG/PNG files into public/images/real/<category>/ —
// files not listed in credits.json are credited as "CivicPulse team (own photo)".

import fs from 'node:fs'
import path from 'node:path'

const OUT = path.resolve('public/images/real')
const PER_CATEGORY = 8
const UA = 'CivicPulse-StudentDemo/1.0 (educational final-year project; non-commercial)'

const QUERIES = {
  pothole: ['pothole road India', 'pothole street', 'potholes road'],
  road_damage: ['damaged road India', 'broken road surface', 'road crack asphalt'],
  drain_blockage: ['clogged drain India', 'open drain garbage India', 'blocked drain'],
  waterlogging: ['waterlogging street India', 'flooded street India', 'flooded road monsoon'],
  water_leakage: ['water pipe leak street', 'burst water main', 'leaking water pipe'],
  no_water: ['water tanker India', 'public water tap India', 'people collecting water India'],
  streetlight: ['street light pole India', 'broken street lamp', 'street lamp night'],
  garbage: ['garbage dump street India', 'overflowing garbage bin', 'garbage roadside India'],
  open_manhole: ['open manhole road', 'manhole cover street', 'missing manhole cover'],
  exposed_wire: ['tangled electric wires India', 'electric pole wires India', 'overhead wires mess'],
}
// "After repair" pool used for evidence photos
const AFTER = {
  pothole: ['road resurfacing asphalt', 'new asphalt road'],
  road_damage: ['road resurfacing asphalt', 'new asphalt road'],
  drain_blockage: ['drain cleaning India', 'clean drainage channel'],
  waterlogging: ['clean road after rain India', 'storm drain grate'],
  water_leakage: ['water pipe repair', 'pipe repair workers'],
  no_water: ['water tap running', 'water supply tap'],
  streetlight: ['LED street light', 'street light repair'],
  garbage: ['clean street India', 'garbage collection truck India'],
  open_manhole: ['manhole cover', 'manhole cover road'],
  exposed_wire: ['electric pole maintenance', 'lineman electric pole India'],
}

const ALLOWED = /^(cc0|public domain|pd|cc[ -]by(-sa)?[ -]?[\d.]*|cc by(-sa)? [\d.]+)/i
const BLOCKED = /(nc|nd)\b|noncommercial|noderiv/i
const strip = (html = '') => html.replace(/<[^>]*>/g, '').replace(/\s+/g, ' ').trim()
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

async function search(q) {
  const url = 'https://commons.wikimedia.org/w/api.php?' + new URLSearchParams({
    action: 'query', generator: 'search', gsrsearch: q, gsrnamespace: '6', gsrlimit: '25',
    prop: 'imageinfo', iiprop: 'url|mime|extmetadata', iiurlwidth: '800', format: 'json', origin: '*',
  })
  const res = await fetch(url, { headers: { 'User-Agent': UA } })
  if (!res.ok) throw new Error(`Search failed (${res.status}) for "${q}"`)
  const json = await res.json()
  return Object.values(json.query?.pages ?? {}).map((p) => {
    const ii = p.imageinfo?.[0] ?? {}
    const md = ii.extmetadata ?? {}
    return {
      title: p.title, mime: ii.mime, thumb: ii.thumburl, page: ii.descriptionurl,
      license: strip(md.LicenseShortName?.value), licenseUrl: md.LicenseUrl?.value ?? '',
      author: strip(md.Artist?.value) || 'Unknown', description: strip(md.ImageDescription?.value).slice(0, 160),
    }
  })
}

async function collect(dir, queries, credits) {
  fs.mkdirSync(dir, { recursive: true })
  const seen = new Set()
  let saved = fs.readdirSync(dir).filter((f) => /\.(jpe?g|png)$/i.test(f)).length
  for (const q of queries) {
    if (saved >= PER_CATEGORY) break
    let results = []
    try { results = await search(q) } catch (e) { console.warn('  ', e.message); continue }
    for (const r of results) {
      if (saved >= PER_CATEGORY) break
      if (!r.thumb || !/image\/(jpeg|png)/.test(r.mime ?? '') || seen.has(r.title)) continue
      if (!ALLOWED.test(r.license) || BLOCKED.test(r.license)) continue
      seen.add(r.title)
      const ext = r.mime === 'image/png' ? 'png' : 'jpg'
      const file = `wc-${String(saved + 1).padStart(2, '0')}.${ext}`
      try {
        const img = await fetch(r.thumb, { headers: { 'User-Agent': UA } })
        if (!img.ok) continue
        fs.writeFileSync(path.join(dir, file), Buffer.from(await img.arrayBuffer()))
        const rel = path.relative(OUT, path.join(dir, file)).split(path.sep).join('/')
        credits[rel] = { title: r.title.replace(/^File:/, ''), author: r.author, license: r.license, licenseUrl: r.licenseUrl, source: r.page, description: r.description, query: q }
        saved++
        process.stdout.write('.')
        await sleep(250)
      } catch { /* skip this image */ }
    }
    await sleep(400)
  }
  return saved
}

const creditsFile = path.join(OUT, 'credits.json')
const credits = fs.existsSync(creditsFile) ? JSON.parse(fs.readFileSync(creditsFile, 'utf8')) : {}

console.log('Downloading openly licensed photos from Wikimedia Commons…')
for (const [cat, qs] of Object.entries(QUERIES)) {
  process.stdout.write(`${cat.padEnd(15)} `)
  const n = await collect(path.join(OUT, cat), qs, credits)
  console.log(` ${n} photos`)
}
for (const [cat, qs] of Object.entries(AFTER)) {
  process.stdout.write(`after/${cat.padEnd(9)} `)
  const n = await collect(path.join(OUT, 'after', cat), qs, credits)
  console.log(` ${n} photos`)
}
fs.writeFileSync(creditsFile, JSON.stringify(credits, null, 1))
console.log(`\nSaved credits for ${Object.keys(credits).length} photos → public/images/real/credits.json`)
console.log('Please look through public/images/real and delete any photo that is unsuitable (faces, number plates, wrong subject).')
console.log('Then run: npm run assign-images')
