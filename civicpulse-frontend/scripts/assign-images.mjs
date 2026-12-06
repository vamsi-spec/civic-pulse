// Gives every complaint and evidence record a real photo from public/images/real/<category>/ (if any exist),
// with credits. Categories without photos keep the generated illustrations.
// Run after: npm run download-images (or after adding your own photos).  Then: npm run export-dataset

import fs from 'node:fs'
import path from 'node:path'

const DATA = path.resolve('public/data'), REAL = path.resolve('public/images/real')
const read = (f) => JSON.parse(fs.readFileSync(path.join(DATA, f), 'utf8'))
const credits = fs.existsSync(path.join(REAL, 'credits.json')) ? JSON.parse(fs.readFileSync(path.join(REAL, 'credits.json'), 'utf8')) : {}
const list = (rel) => {
  const dir = path.join(REAL, rel)
  return fs.existsSync(dir) ? fs.readdirSync(dir).filter((f) => /\.(jpe?g|png|webp)$/i.test(f)).sort().map((f) => `${rel}/${f}`) : []
}
const hash = (s) => { let h = 2166136261; for (const ch of s) { h ^= ch.charCodeAt(0); h = Math.imul(h, 16777619) } return Math.abs(h) }
const creditFor = (rel) => {
  const c = credits[rel]
  return c ? { author: c.author, license: c.license, licenseUrl: c.licenseUrl, source: c.source, sourceName: 'Wikimedia Commons' }
    : { author: 'CivicPulse team', license: 'Own photo', licenseUrl: '', source: '', sourceName: 'Team photo' }
}
const ILLUSTRATION = { author: 'CivicPulse', license: 'Generated illustration', licenseUrl: '', source: '', sourceName: 'Illustration' }

const complaints = read('complaints.json')
const evidence = read('evidence.json')
const pools = {}
const stats = {}
for (const c of complaints) {
  pools[c.category] ??= list(c.category)
  const pool = pools[c.category]
  if (pool.length) {
    const rel = pool[hash(c.id) % pool.length]
    c.photo = `/images/real/${rel}`
    c.photoCredit = creditFor(rel)
  } else {
    c.photo = `/images/categories/${c.category}.svg`
    c.photoCredit = ILLUSTRATION
  }
  stats[c.category] = pool.length
}
const byId = Object.fromEntries(complaints.map((c) => [c.id, c]))
for (const e of evidence) {
  const c = byId[e.complaintId]
  const after = list(`after/${e.category}`)
  e.beforePhoto = c?.photo ?? `/images/evidence/${e.category}-before.svg`
  e.beforeCredit = c?.photoCredit ?? ILLUSTRATION
  if (after.length) { const rel = after[hash(e.id) % after.length]; e.afterPhoto = `/images/real/${rel}`; e.afterCredit = creditFor(rel) }
  else { e.afterPhoto = `/images/evidence/${e.category}-after.svg`; e.afterCredit = ILLUSTRATION }
}
fs.writeFileSync(path.join(DATA, 'complaints.json'), JSON.stringify(complaints))
fs.writeFileSync(path.join(DATA, 'evidence.json'), JSON.stringify(evidence))

// public list of credits for the Dataset page
const used = new Set([...complaints.map((c) => c.photo), ...evidence.flatMap((e) => [e.beforePhoto, e.afterPhoto])])
const creditList = [...used].filter((p) => p.startsWith('/images/real/')).sort().map((p) => ({ file: p, ...creditFor(p.replace('/images/real/', '')) }))
fs.writeFileSync(path.join(DATA, 'photo_credits.json'), JSON.stringify(creditList))

const real = complaints.filter((c) => c.photo.startsWith('/images/real/')).length
console.log('Photos per category:', stats)
console.log(`${real} of ${complaints.length} complaints now use real photos; ${creditList.length} distinct photos credited.`)
