// Converts the official GVMC ward boundary file (KML) into the GeoJSON the data generator uses.
//   node scripts/import-wards.mjs [path/to/file.kml]
// Input  (default): data/raw/gvmc-wards-2024.kml  – 98 GVMC wards, OpenCity.in (public domain), source Esri India Living Atlas
// Output: data/raw/gvmc-wards-2024.geojson         – one Polygon per ward, simplified to ~5 m, zones filled in
// Optional: data/raw/gvmc-ward-names.csv (ward_no,locality) – type locality names here; the generator shows them.

import fs from 'node:fs'
import path from 'node:path'

const src = path.resolve(process.argv[2] ?? 'data/raw/gvmc-wards-2024.kml')
const out = path.resolve('data/raw/gvmc-wards-2024.geojson')
const kml = fs.readFileSync(src, 'utf8')

const R = 6371008.8, rad = Math.PI / 180
const xy = ([lng, lat], lat0) => [lng * rad * R * Math.cos(lat0 * rad), lat * rad * R] // local metres

// Douglas–Peucker on one closed ring (keeps the shape within `tol` metres)
function simplify(ring, tol) {
  if (ring.length < 8) return ring
  const lat0 = ring[0][1], P = ring.map((p) => xy(p, lat0)), keep = new Uint8Array(ring.length)
  keep[0] = keep[ring.length - 1] = 1
  const stack = [[0, ring.length - 1]]
  while (stack.length) {
    const [a, b] = stack.pop()
    let best = -1, bd = 0
    const [x1, y1] = P[a], [x2, y2] = P[b], L = Math.hypot(x2 - x1, y2 - y1)
    for (let i = a + 1; i < b; i++) {
      const [x, y] = P[i]
      const d = L ? Math.abs((y2 - y1) * x - (x2 - x1) * y + x2 * y1 - y2 * x1) / L : Math.hypot(x - x1, y - y1)
      if (d > bd) { bd = d; best = i }
    }
    if (bd > tol) { keep[best] = 1; stack.push([a, best], [best, b]) }
  }
  const r = ring.filter((_, i) => keep[i])
  return r.length >= 4 ? r : ring
}
const areaKm2 = (ring) => {
  const lat0 = ring[0][1], P = ring.map((p) => xy(p, lat0))
  let s = 0
  for (let i = 0; i < P.length - 1; i++) s += P[i][0] * P[i + 1][1] - P[i + 1][0] * P[i][1]
  return Math.abs(s) / 2 / 1e6
}
const centroid = (ring) => [ring.reduce((s, p) => s + p[0], 0) / ring.length, ring.reduce((s, p) => s + p[1], 0) / ring.length]
const r5 = (x) => Math.round(x * 1e5) / 1e5

const wards = [...kml.matchAll(/<Placemark>([\s\S]*?)<\/Placemark>/g)].map(([, pm]) => {
  const data = Object.fromEntries([...pm.matchAll(/<SimpleData name="([^"]+)">([\s\S]*?)<\/SimpleData>/g)].map((m) => [m[1], m[2].trim()]))
  const rings = [...pm.matchAll(/<outerBoundaryIs>[\s\S]*?<coordinates>([\s\S]*?)<\/coordinates>/g)]
    .map(([, c]) => c.trim().split(/\s+/).map((t) => t.split(',').slice(0, 2).map(Number)))
  const ring = rings.sort((a, b) => areaKm2(b) - areaKm2(a))[0] // largest part (every ward here has one)
  if (ring[0][0] !== ring.at(-1)[0] || ring[0][1] !== ring.at(-1)[1]) ring.push(ring[0])
  const number = Number(String(data.sourcewardcode ?? '').replace(/\D/g, '') || data.ward_lgd_name?.match(/(\d+)\s*$/)?.[1])
  return { number, lgdCode: data.ward_lgd_code ? String(Math.round(Number(data.ward_lgd_code))) : null, zone: data.zone || null, ring, parts: rings.length }
}).sort((a, b) => a.number - b.number)

if (wards.length !== new Set(wards.map((w) => w.number)).size) throw new Error('Duplicate ward numbers in the KML')

// Some wards have no zone in the file: take the zone of the nearest ward that has one (marked as inferred)
for (const w of wards) w.c = centroid(w.ring)
for (const w of wards.filter((x) => !x.zone)) {
  const near = wards.filter((x) => x.zone).sort((a, b) => Math.hypot(a.c[0] - w.c[0], a.c[1] - w.c[1]) - Math.hypot(b.c[0] - w.c[0], b.c[1] - w.c[1]))[0]
  w.zone = near.zone; w.zoneInferred = true
}

const names = new Map()
const namesFile = path.resolve('data/raw/gvmc-ward-names.csv')
if (fs.existsSync(namesFile)) {
  for (const line of fs.readFileSync(namesFile, 'utf8').split(/\r?\n/).slice(1)) {
    const [no, ...rest] = line.split(','); const name = rest.join(',').trim().replace(/^"|"$/g, '')
    if (no && name) names.set(Number(no), name)
  }
}

let before = 0, after = 0
const features = wards.map((w) => {
  const simple = simplify(w.ring, 5).map(([x, y]) => [r5(x), r5(y)])
  before += w.ring.length; after += simple.length
  return {
    type: 'Feature',
    properties: {
      number: w.number, zone: w.zone.replace('-', ' '), zoneInferred: !!w.zoneInferred, lgdCode: w.lgdCode,
      locality: names.get(w.number) ?? null, areaKm2: Math.round(areaKm2(w.ring) * 100) / 100,
    },
    geometry: { type: 'Polygon', coordinates: [simple] },
  }
})
fs.writeFileSync(out, JSON.stringify({
  type: 'FeatureCollection',
  source: 'GVMC ward boundaries (98 wards, 2024). OpenCity.in, public domain; data from Esri India Living Atlas.',
  features,
}))
const total = features.reduce((s, f) => s + f.properties.areaKm2, 0)
console.log(`${features.length} wards, ${Math.round(total)} km², ${before} → ${after} boundary points; ` +
  `${wards.filter((w) => w.zoneInferred).length} zones inferred, ${names.size} locality names → ${path.relative(process.cwd(), out)}`)
