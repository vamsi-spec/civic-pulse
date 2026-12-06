// CivicPulse demo data generator
// Creates realistic, clearly-synthetic data for Visakhapatnam and writes it to public/data/.
// Run: npm run generate-data   (same seed => same data every time)

import fs from 'node:fs'
import path from 'node:path'

const OUT = path.resolve('public/data')
fs.mkdirSync(OUT, { recursive: true })

// ---------- helpers ----------
let seed = 20261107
const rand = () => { seed |= 0; seed = (seed + 0x6d2b79f5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296 }
const pick = (a) => a[Math.floor(rand() * a.length)]
const between = (a, b) => a + rand() * (b - a)
const int = (a, b) => Math.floor(between(a, b + 1))
const gauss = () => { let u = 0, v = 0; while (!u) u = rand(); while (!v) v = rand(); return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v) }
const weighted = (items, w) => { const s = w.reduce((a, b) => a + b, 0); let r = rand() * s; for (let i = 0; i < items.length; i++) { r -= w[i]; if (r <= 0) return items[i] } return items.at(-1) }
const round = (x, d = 2) => Math.round(x * 10 ** d) / 10 ** d
const HOUR = 3600e3, DAY = 24 * HOUR
const END = new Date('2026-11-07T18:00:00+05:30').getTime()
const START = END - 365 * DAY
const iso = (t) => new Date(t).toISOString()
const distM = (a, b) => { const R = 6371e3, r = Math.PI / 180; const dLat = (b[0] - a[0]) * r, dLng = (b[1] - a[1]) * r; const h = Math.sin(dLat / 2) ** 2 + Math.cos(a[0] * r) * Math.cos(b[0] * r) * Math.sin(dLng / 2) ** 2; return 2 * R * Math.asin(Math.sqrt(h)) }
const offset = ([lat, lng], m, ang) => [lat + (m * Math.cos(ang)) / 111320, lng + (m * Math.sin(ang)) / (111320 * Math.cos(lat * Math.PI / 180))]
const write = (name, data) => fs.writeFileSync(path.join(OUT, name), JSON.stringify(data))
const median = (a) => { if (!a.length) return null; const s = [...a].sort((x, y) => x - y); const m = s.length >> 1; return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2 }
const gini = (vals) => { const v = [...vals].sort((a, b) => a - b); const n = v.length, sum = v.reduce((a, b) => a + b, 0); if (!sum) return 0; let c = 0; v.forEach((x, i) => { c += (2 * (i + 1) - n - 1) * x }); return c / (n * sum) }

// ---------- reference data ----------
const DEPARTMENTS = [
  { id: 'roads', name: 'Roads & Buildings', head: 'G. Ramesh Babu' },
  { id: 'drainage', name: 'Drainage & Storm Water', head: 'V. Sai Kiran' },
  { id: 'water', name: 'Water Supply', head: 'T. Madhavi Latha' },
  { id: 'electrical', name: 'Electrical & Streetlights', head: 'N. Prakash Rao' },
  { id: 'sanitation', name: 'Sanitation & Waste', head: 'Ch. Bhavani Shankar' },
]

// color = Tableau 10 categorical palette (designed so categories stay distinguishable, incl. for colourblind users)
// base = typical complaints per month per category (before seasonal and monsoon effects).
// Calibrated so the yearly mix is close to real Indian municipal data (BBMP Bengaluru, OpenCity 2020–2025:
// streetlights ~33–40%, solid waste ~25–30%, roads ~15%), with extra monsoon drainage load for coastal Visakhapatnam.
const CATEGORIES = [
  { id: 'pothole', name: 'Pothole', dept: 'roads', severity: 0.6, slaHours: 72, safety: false, color: '#9C755F', monsoon: 1.6, base: 9 },
  { id: 'road_damage', name: 'Road Damage', dept: 'roads', severity: 0.5, slaHours: 120, safety: false, color: '#F28E2B', monsoon: 1.3, base: 6 },
  { id: 'drain_blockage', name: 'Drain Blockage', dept: 'drainage', severity: 0.6, slaHours: 48, safety: false, color: '#4E79A7', monsoon: 2.4, base: 8 },
  { id: 'waterlogging', name: 'Waterlogging', dept: 'drainage', severity: 0.7, slaHours: 24, safety: false, color: '#76B7B2', monsoon: 4.0, base: 4 },
  { id: 'water_leakage', name: 'Water Leakage', dept: 'water', severity: 0.5, slaHours: 48, safety: false, color: '#B07AA1', monsoon: 1.0, base: 6 },
  { id: 'no_water', name: 'No Water Supply', dept: 'water', severity: 0.7, slaHours: 24, safety: false, color: '#BAB0AC', monsoon: 0.7, base: 4 },
  { id: 'streetlight', name: 'Streetlight Failure', dept: 'electrical', severity: 0.4, slaHours: 72, safety: false, color: '#EDC948', monsoon: 1.2, base: 38 },
  { id: 'garbage', name: 'Garbage Not Collected', dept: 'sanitation', severity: 0.5, slaHours: 24, safety: false, color: '#59A14F', monsoon: 1.3, base: 28 },
  { id: 'open_manhole', name: 'Open Manhole', dept: 'drainage', severity: 1.0, slaHours: 6, safety: true, color: '#E15759', monsoon: 1.8, base: 2 },
  { id: 'exposed_wire', name: 'Exposed Electrical Wire', dept: 'electrical', severity: 1.0, slaHours: 4, safety: true, color: '#FF9DA7', monsoon: 1.6, base: 1.5 },
]
const CAT = Object.fromEntries(CATEGORIES.map((c) => [c.id, c]))


const FIRST = ['Ramesh', 'Suresh', 'Lakshmi', 'Padma', 'Srinivas', 'Venkata', 'Sai', 'Kiran', 'Anitha', 'Ravi', 'Satya', 'Durga', 'Naveen', 'Swathi', 'Harish', 'Bhavani', 'Prasad', 'Sridevi', 'Mahesh', 'Kavya', 'Teja', 'Sravani', 'Rajesh', 'Divya', 'Ganesh', 'Keerthi', 'Pavan', 'Haritha', 'Chandra', 'Mounika', 'Vijay', 'Sirisha', 'Ashok', 'Lavanya', 'Murali', 'Bhargavi', 'Raju', 'Pallavi', 'Krishna', 'Aruna']
const LAST = ['Rao', 'Naidu', 'Reddy', 'Varma', 'Kumar', 'Prasad', 'Devi', 'Sharma', 'Raju', 'Murthy', 'Chowdary', 'Babu', 'Lakshmi', 'Patnaik', 'Sastry']
const INIT = ['K.', 'P.', 'S.', 'V.', 'M.', 'B.', 'G.', 'T.', 'N.', 'Ch.', 'D.', 'R.', 'A.', 'Y.']
const person = () => `${pick(INIT)} ${pick(FIRST)} ${pick(LAST)}`

const LANDMARKS = ['near the bus stop', 'opposite the temple', 'beside the primary school', 'near the ration shop', 'at the main junction', 'behind the market', 'near the community hall', 'in front of the medical store', 'near the water tank', 'on the 2nd lane', 'near the park entrance', 'beside the petrol bunk', 'near the church', 'opposite the bank ATM', 'near the RTC complex']
const TEXT = {
  pothole: ['Big pothole on the road {lm}, two-wheelers are slipping', 'Deep pothole {lm} filled with water, very dangerous at night', 'Multiple potholes {lm}, vehicles getting damaged', 'Pothole getting bigger every day {lm}'],
  road_damage: ['Road surface completely broken {lm}', 'Road caved in partially {lm} after rains', 'Cement road cracked and uneven {lm}', 'Road edge washed away {lm}'],
  drain_blockage: ['Drain blocked with plastic and silt {lm}, bad smell', 'Side drain overflowing {lm}', 'Drain not cleaned for weeks {lm}, mosquitoes increasing', 'Drainage water stagnant {lm}'],
  waterlogging: ['Heavy waterlogging {lm} after rain, knee-deep water', 'Water not draining from the road {lm}', 'Houses getting flooded {lm} during rain', 'Road submerged {lm}, cannot walk'],
  water_leakage: ['Water pipeline leaking {lm}, lot of water wasted', 'Pipe burst {lm}', 'Drinking water leaking from valve {lm}', 'Continuous leakage from main line {lm}'],
  no_water: ['No municipal water supply for 3 days {lm}', 'Very low pressure water supply {lm}', 'Water supply irregular {lm}', 'Muddy water coming in tap {lm}'],
  streetlight: ['Streetlight not working {lm}, very dark at night', 'Three streetlights off {lm}', 'Streetlight flickering {lm}', 'Entire lane without lights {lm}'],
  garbage: ['Garbage not collected for 4 days {lm}', 'Overflowing garbage bin {lm}, stray dogs', 'Waste dumped on roadside {lm}', 'Garbage burning {lm}, smoke problem'],
  open_manhole: ['Manhole cover missing {lm}, extremely dangerous', 'Open manhole on the road {lm}, child almost fell', 'Broken manhole lid {lm}, urgent', 'Open drain chamber {lm} without cover'],
  exposed_wire: ['Live electric wire hanging low {lm}', 'Exposed wires at streetlight pole {lm}, sparks seen', 'Electric cable fallen on the road {lm} after rain', 'Open junction box with wires {lm}'],
}
const describe = (cat) => pick(TEXT[cat]).replace('{lm}', pick(LANDMARKS))

// ---------- wards: the 98 real GVMC wards ----------
// Boundaries: data/raw/gvmc-wards-2024.geojson, made by `npm run import-wards` from the GVMC ward KML
// (OpenCity.in, public domain; data from Esri India Living Atlas).
// Population: Andhra Pradesh ward delimitation draws wards with roughly equal population (±10%), so every ward gets
// the average share of the GVMC 2011 census population with a ±10% variation. These are ESTIMATES and are labelled so.
const WARD_FILE = path.resolve('data/raw/gvmc-wards-2024.geojson')
if (!fs.existsSync(WARD_FILE)) throw new Error('Ward boundaries missing: put the GVMC ward KML in data/raw/ and run "npm run import-wards".')
const GVMC_POPULATION_2011 = 1869729 // GVMC M.Corp. 1,728,128 + Anakapalle 86,519 + Bheemili 55,082 (Census 2011, approx.)
const VOLUME = 2.0 // complaint volume relative to the original 25-ward demo (the real area is larger and more populous)
const insideRing = (ring, lng, lat) => { // ray casting on [lng, lat] pairs
  let inside = false
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i], [xj, yj] = ring[j]
    if ((yi > lat) !== (yj > lat) && lng < ((xj - xi) * (lat - yi)) / (yj - yi) + xi) inside = !inside
  }
  return inside
}
const wardFeatures = JSON.parse(fs.readFileSync(WARD_FILE, 'utf8')).features.sort((a, b) => a.properties.number - b.properties.number)
const avgPop = GVMC_POPULATION_2011 / wardFeatures.length
const wards = wardFeatures.map((f) => {
  const ring = f.geometry.coordinates[0], p = f.properties
  const lngs = ring.map((x) => x[0]), lats = ring.map((x) => x[1])
  const bbox = [Math.min(...lngs), Math.min(...lats), Math.max(...lngs), Math.max(...lats)]
  const pop = Math.round(avgPop * between(0.9, 1.1))
  const w = {
    id: p.number, number: p.number, name: p.locality || `Ward ${p.number}`, zone: p.zone, zoneInferred: p.zoneInferred,
    lgdCode: p.lgdCode, population: pop, areaKm2: p.areaKm2, density: Math.round(pop / p.areaKm2),
    ring, bbox, activity: between(0.55, 1.6), // how often residents report (drives blind-spot analysis)
  }
  // a point inside the ward close to its middle, used as the ward centre
  const mid = [(bbox[1] + bbox[3]) / 2, (bbox[0] + bbox[2]) / 2]
  w.center = insideRing(ring, mid[1], mid[0]) ? mid.map((x) => round(x, 5)) : (() => { // fall back to the inside vertex average
    for (let k = 0; k < 400; k++) { const q = [between(bbox[1], bbox[3]), between(bbox[0], bbox[2])]; if (insideRing(ring, q[1], q[0])) return q.map((x) => round(x, 5)) }
    return [lats[0], lngs[0]]
  })()
  // large outer wards are mostly hills, fields and water: complaints cluster around a few settlements
  w.anchors = []
  const nAnchors = p.areaKm2 < 3 ? 0 : Math.min(6, Math.ceil(p.areaKm2 / 5))
  while (w.anchors.length < nAnchors) { const q = [between(bbox[1], bbox[3]), between(bbox[0], bbox[2])]; if (insideRing(ring, q[1], q[0])) w.anchors.push(q) }
  return w
})
const WARD = Object.fromEntries(wards.map((w) => [w.id, w]))
const pointInWard = (w) => {
  for (let k = 0; k < 500; k++) {
    let q
    if (w.anchors.length && rand() < 0.85) q = offset(pick(w.anchors), Math.abs(gauss()) * 450, rand() * 2 * Math.PI)
    else q = [between(w.bbox[1], w.bbox[3]), between(w.bbox[0], w.bbox[2])]
    if (insideRing(w.ring, q[1], q[0])) return [round(q[0], 6), round(q[1], 6)]
  }
  return w.center
}
const wardOf = (pt) => {
  for (const w of wards) if (pt[1] >= w.bbox[0] && pt[1] <= w.bbox[2] && pt[0] >= w.bbox[1] && pt[0] <= w.bbox[3] && insideRing(w.ring, pt[1], pt[0])) return w
  let best = wards[0], bd = Infinity // just outside the city edge (e.g. a hotspot spreading onto the beach): nearest ward
  for (const w of wards) { const d = distM(pt, w.center); if (d < bd) { bd = d; best = w } }
  return best
}
// Hotspot wards: dense urban wards spread across the city (no randomness, so the choice is stable)
const urbanByDensity = wards.filter((w) => w.areaKm2 < 4).sort((a, b) => b.density - a.density)
const HOTSPOT_WARDS = []
for (const w of urbanByDensity) {
  if (HOTSPOT_WARDS.length === 11) break
  if (HOTSPOT_WARDS.every((h) => distM(h.center, w.center) > 1500)) HOTSPOT_WARDS.push(w)
}
// Blind spots: dense wards whose residents report much less than their need suggests
const BLIND_SPOTS = urbanByDensity.filter((w) => !HOTSPOT_WARDS.includes(w)).filter((_, i) => i % 4 === 1).slice(0, 8)
for (const w of BLIND_SPOTS) w.activity = 0.45

const wardsGeo = {
  type: 'FeatureCollection',
  source: 'GVMC ward boundaries, 98 wards (2024): OpenCity.in, public domain, from Esri India Living Atlas. Populations are estimates.',
  features: wards.map((w) => ({
    type: 'Feature',
    properties: { id: w.id, number: w.number, name: w.name, zone: w.zone, population: w.population, populationEstimated: true, areaKm2: w.areaKm2, density: w.density, lgdCode: w.lgdCode },
    geometry: { type: 'Polygon', coordinates: [w.ring] },
  })),
}

// ---------- weather (daily rainfall, monsoon Jun–Oct, two cyclone spikes) ----------
const MONTH_RAIN = [8, 10, 9, 18, 55, 105, 140, 150, 175, 230, 95, 25] // mm/month approx
// Real weather (Open-Meteo archive) is used when data/raw/open-meteo-visakhapatnam.json exists (npm run fetch-weather);
// otherwise a synthetic monsoon pattern is generated. The random draws are kept identical either way.
const REAL_WEATHER_FILE = path.resolve('data/raw/open-meteo-visakhapatnam.json')
const realWeather = fs.existsSync(REAL_WEATHER_FILE) ? Object.fromEntries(JSON.parse(fs.readFileSync(REAL_WEATHER_FILE, 'utf8')).days.map((x) => [x.date, x])) : null
const weather = []
for (let t = START; t <= END + 30 * DAY; t += DAY) {
  const d = new Date(t), m = d.getMonth()
  const wetDays = [2, 2, 2, 3, 6, 11, 14, 14, 14, 13, 7, 3][m]
  let rain = rand() < wetDays / 30 ? (MONTH_RAIN[m] / wetDays) * Math.max(0.2, 1 + gauss() * 0.8) : 0
  const ds = iso(t).slice(0, 10)
  if (['2026-10-14', '2026-10-15', '2026-10-16'].includes(ds)) rain = 95 + rand() * 60 // cyclone
  if (['2026-08-02', '2026-08-03'].includes(ds)) rain = 70 + rand() * 30
  let tempMax = round(29 + 4 * Math.sin(((m - 2) / 12) * 2 * Math.PI) + gauss(), 1)
  const humidity = Math.round(68 + (m >= 5 && m <= 9 ? 14 : 0) + gauss() * 5)
  const real = realWeather?.[ds]
  if (real) { rain = real.rainfallMm; tempMax = real.tempMax ?? tempMax }
  weather.push({ date: ds, rainfallMm: round(Math.max(0, rain), 1), tempMax, humidity, forecast: t > END, source: real ? 'open-meteo' : 'synthetic' })
}
const rainBy = Object.fromEntries(weather.map((w) => [w.date, w.rainfallMm]))
const recentRain = (t) => { let s = 0; for (let k = 0; k < 3; k++) s += rainBy[iso(t - k * DAY).slice(0, 10)] || 0; return s }

// ---------- staff ----------
const users = []
let uid = 1
const addUser = (role, extra) => { const name = person(); const u = { id: `U${String(uid++).padStart(3, '0')}`, name, role, email: `${name.split(' ').slice(-2).join('.').toLowerCase()}${uid}@gvmc-demo.in`, phone: `+91 9${int(100000000, 999999999)}`, active: rand() > 0.06, lastLogin: iso(END - int(1, 400) * HOUR), ...extra }; users.push(u); return u }
const officers = Array.from({ length: 20 }, (_, k) => addUser('officer', { wards: [1, 2, 3, 4, 5].map((x) => k * 5 + x).filter((x) => x <= wards.length), department: null }))
const fieldStaff = DEPARTMENTS.flatMap((d) => Array.from({ length: 3 }, () => addUser('field', { department: d.id })))
const reviewers = DEPARTMENTS.slice(0, 4).map((d) => addUser('reviewer', { department: d.id }))
addUser('commissioner', {}); addUser('admin', {}); addUser('admin', {})
// Demo login accounts map onto real staff records (renaming uses no random numbers, so the rest of the data is unchanged)
const rename = (u, name) => { u.name = name; u.email = `${name.split(' ').slice(-2).join('.').toLowerCase()}@gvmc-demo.in` }
rename(officers[0], 'K. Ravi Teja'); officers[0].wards = [...wards].sort((a, b) => distM(a.center, HOTSPOT_WARDS[0].center) - distM(b.center, HOTSPOT_WARDS[0].center)).slice(0, 4).map((w) => w.id).sort((a, b) => a - b)
rename(fieldStaff.find((u) => u.department === 'drainage'), 'B. Suresh Kumar')
rename(reviewers[0], 'M. Anitha Devi')
rename(users.find((u) => u.role === 'commissioner'), 'Dr. S. Venkatesh')
rename(users.find((u) => u.role === 'admin'), 'P. Harsha Vardhan')

// ---------- complaint arrivals ----------
const monthFactor = (m) => [0.8, 0.75, 0.8, 0.85, 0.95, 1.1, 1.25, 1.3, 1.35, 1.45, 1.05, 0.9][m]
const HOTSPOTS = [
  { ward: HOTSPOT_WARDS[0].id, cat: 'drain_blockage' }, { ward: HOTSPOT_WARDS[0].id, cat: 'waterlogging' }, { ward: HOTSPOT_WARDS[1].id, cat: 'waterlogging' },
  { ward: HOTSPOT_WARDS[2].id, cat: 'pothole' }, { ward: HOTSPOT_WARDS[3].id, cat: 'pothole' }, { ward: HOTSPOT_WARDS[4].id, cat: 'garbage' },
  { ward: HOTSPOT_WARDS[5].id, cat: 'garbage' }, { ward: HOTSPOT_WARDS[6].id, cat: 'streetlight' }, { ward: HOTSPOT_WARDS[7].id, cat: 'water_leakage' },
  { ward: HOTSPOT_WARDS[8].id, cat: 'road_damage' }, { ward: HOTSPOT_WARDS[9].id, cat: 'no_water' }, { ward: HOTSPOT_WARDS[10].id, cat: 'drain_blockage' },
].map((h, i) => ({ ...h, id: `HS-${String(i + 1).padStart(2, '0')}`, center: pointInWard(WARD[h.ward]), spread: between(70, 140) }))

const complaints = []
let cid = 1
const nextId = () => `CP-AP-${String(cid++).padStart(5, '0')}`

function makeComplaint({ t, cat, pt, text, citizen, dupOf = null, recurOf = null, hotspot = null }) {
  const ward = wardOf(pt)
  const c = CAT[cat]
  const item = {
    id: nextId(), category: cat, department: c.dept, description: text ?? describe(cat),
    lat: pt[0], lng: pt[1], ward: ward.id, wardName: ward.name,
    address: `${pick(['Door No.', 'Plot', 'H.No.'])} ${int(1, 60)}-${int(1, 120)}, ${ward.name}, Visakhapatnam`,
    citizen: citizen ?? person(), phone: `+91 ${pick(['9', '8', '7', '6'])}${int(100000000, 999999999)}`.replace(/(\d{5})(\d{5})$/, '$1 $2'),
    source: weighted(['Mobile App', 'Web Portal', 'Call Centre', 'Ward Secretariat'], [55, 20, 15, 10]),
    createdAt: iso(t), dueAt: iso(t + c.slaHours * HOUR),
    photo: `/images/categories/${cat}.svg`,
    _t: t, _dupOf: dupOf, _recurOf: recurOf, _hotspot: hotspot,
  }
  complaints.push(item)
  return item
}

// background demand
for (let t = START; t < END; t += DAY) {
  const m = new Date(t).getMonth()
  const rain = recentRain(t)
  for (const c of CATEGORIES) {
    const monsoonBoost = 1 + (c.monsoon - 1) * Math.min(1, rain / 45)
    const lambda = (c.base / 30) * monthFactor(m) * monsoonBoost * VOLUME
    let n = 0; let p = Math.exp(-lambda), s = p; const u = rand(); while (u > s && n < 30) { n++; p *= lambda / n; s += p }
    for (let k = 0; k < n; k++) {
      const w = weighted(wards, wards.map((x) => x.activity * x.population))
      makeComplaint({ t: t + between(6, 22) * HOUR, cat: c.id, pt: pointInWard(w) })
    }
  }
}
// a few fresh public-safety reports (last 2 days)
for (let k = 0; k < 6; k++) {
  const cat = k % 2 ? 'exposed_wire' : 'open_manhole'
  makeComplaint({ t: END - between(1, 46) * HOUR, cat, pt: pointInWard(pick(wards)) })
}
// hotspot demand
for (const h of HOTSPOTS) {
  const count = int(20, 38)
  for (let k = 0; k < count; k++) {
    let t = START + rand() * 365 * DAY
    if (CAT[h.cat].monsoon > 1.5 && rand() < 0.6) t = new Date('2026-06-01').getTime() + rand() * 150 * DAY
    else if (rand() < 0.45) t = END - rand() * 170 * DAY // an active hotspot: many of its reports are recent
    if (t > END) t = END - rand() * 20 * DAY
    const pt = offset(h.center, Math.abs(gauss()) * h.spread, rand() * 2 * Math.PI).map((x) => round(x, 6))
    makeComplaint({ t, cat: h.cat, pt, hotspot: h.id })
  }
}
complaints.sort((a, b) => a._t - b._t)

// planted follow-on issues: drain blockage -> waterlogging -> potholes / road damage
for (const o of [...complaints]) {
  const follow = o.category === 'drain_blockage' ? [['waterlogging', 0.3, 2, 9]] : o.category === 'waterlogging' ? [['pothole', 0.35, 6, 20], ['road_damage', 0.2, 8, 25]] : []
  for (const [cat, p, d0, d1] of follow) {
    if (rand() > p) continue
    const t = o._t + between(d0, d1) * DAY
    if (t > END) continue
    makeComplaint({ t, cat, pt: offset([o.lat, o.lng], between(30, 250), rand() * 6.28).map((x) => round(x, 6)) })
  }
}
complaints.sort((a, b) => a._t - b._t)

// planted duplicates (~9%): same issue reported again nearby within days
const originals = [...complaints]
for (const o of originals) {
  if (rand() < 0.07) {
    const copies = weighted([1, 2, 3, 4], [60, 25, 10, 5])
    for (let k = 0; k < copies; k++) {
      const t = o._t + between(2, 96) * HOUR
      if (t > END) continue
      const pt = offset([o.lat, o.lng], between(5, 55), rand() * 2 * Math.PI).map((x) => round(x, 6))
      const text = rand() < 0.5 ? o.description : describe(o.category)
      makeComplaint({ t, cat: o.category, pt, text, dupOf: o.id, hotspot: o._hotspot })
    }
  }
}
complaints.sort((a, b) => a._t - b._t)

// ---------- lifecycle: status, history, assignment ----------
const pickStaff = (dept) => pick(fieldStaff.filter((u) => u.department === dept))
const pickReviewer = (dept) => reviewers.find((r) => r.department === dept) ?? reviewers[0]
for (const c of complaints) {
  const cat = CAT[c.category]
  const age = (END - c._t) / HOUR
  const staff = pickStaff(c.department)
  const officer = officers.find((o) => o.wards.includes(c.ward)) ?? officers[0]
  const history = [{ status: 'Submitted', at: c.createdAt, by: c.citizen, note: `Received via ${c.source}` }]
  // how long this one takes: lognormal around the SLA, slower in monsoon and in some wards
  const wardSlow = 0.8 + ((c.ward * 37) % 10) / 12
  const monsoon = [5, 6, 7, 8, 9].includes(new Date(c._t).getMonth()) ? 1.35 : 1
  let resHours = cat.slaHours * Math.exp(gauss() * 0.45) * 0.42 * wardSlow * monsoon
  if (rand() < 0.08) resHours *= between(4, 20) // slow tail
  if (age < 90 * 24 && rand() < (age < 30 * 24 ? 0.3 : 0.18)) resHours = age + between(24, 500) // backlog: still pending today
  if (cat.safety) resHours = cat.slaHours * Math.exp(gauss() * 0.6) * 0.9
  const ackH = between(0.3, cat.safety ? 1.5 : 10)
  c.assignedTo = null; c.officer = officer.name; c.closedAt = null; c.resolvedAt = null
  if (c._dupOf) {
    c.status = age > 30 ? 'Merged' : 'Open'
    if (age > 30) history.push({ status: 'Merged', at: iso(c._t + 30 * HOUR), by: officer.name, note: `Grouped with ${c._dupOf} as the same issue` })
  } else if (age < ackH) {
    c.status = 'Open'
  } else {
    history.push({ status: 'Assigned', at: iso(c._t + ackH * HOUR), by: officer.name, note: `Assigned to ${staff.name}` })
    c.assignedTo = staff.name
    const startH = ackH + between(1, Math.max(2, resHours * 0.3))
    if (age < startH) c.status = 'Assigned'
    else {
      history.push({ status: 'In Progress', at: iso(c._t + startH * HOUR), by: staff.name, note: 'Inspection started' })
      if (age < resHours) c.status = 'In Progress'
      else {
        c.resolvedAt = iso(c._t + resHours * HOUR)
        history.push({ status: 'Resolved', at: c.resolvedAt, by: staff.name, note: 'Work completed, evidence uploaded' })
        const reviewH = resHours + (rand() < 0.15 ? between(48, 400) : between(4, 40))
        if (age < reviewH) c.status = 'Resolved'
        else {
          const rv = pickReviewer(c.department)
          if (rand() < 0.06) {
            history.push({ status: 'Reopened', at: iso(c._t + reviewH * HOUR), by: rv.name, note: 'After-photo does not show completed repair' })
            const fixH = reviewH + between(12, 72)
            if (age < fixH) c.status = 'Reopened'
            else {
              c.resolvedAt = iso(c._t + fixH * HOUR)
              history.push({ status: 'Resolved', at: c.resolvedAt, by: staff.name, note: 'Rework completed' })
              history.push({ status: 'Closed', at: iso(c._t + (fixH + 10) * HOUR), by: rv.name, note: 'Verified with evidence' })
              c.status = 'Closed'; c.closedAt = iso(c._t + (fixH + 10) * HOUR)
            }
          } else {
            history.push({ status: 'Closed', at: iso(c._t + reviewH * HOUR), by: rv.name, note: 'Verified with evidence' })
            c.status = 'Closed'; c.closedAt = iso(c._t + reviewH * HOUR)
          }
        }
      }
    }
  }
  if (cat.safety && age < 60 && !c._dupOf) { c.history = history.filter((h) => ['Submitted', 'Assigned'].includes(h.status)); c.status = c.history.length > 1 ? 'Assigned' : 'Open'; c.resolvedAt = null; c.closedAt = null }
  else c.history = history
  const doneAt = c.resolvedAt ? new Date(c.resolvedAt).getTime() : END
  c.resolutionHours = c.resolvedAt ? round((new Date(c.resolvedAt).getTime() - c._t) / HOUR, 1) : null
  c.overdue = c.status !== 'Merged' && doneAt > new Date(c.dueAt).getTime()
  c.isOpen = ['Open', 'Assigned', 'In Progress', 'Reopened'].includes(c.status)
}

// ---------- planted recurrences: same issue reported again after closure ----------
const closedPool = complaints.filter((c) => c.status === 'Closed' && !c._dupOf && !CAT[c.category].safety && END - new Date(c.closedAt).getTime() > 10 * DAY)
const recurrences = []
for (let k = 0; k < 45 && closedPool.length; k++) {
  const e = closedPool.splice(Math.floor(rand() * closedPool.length), 1)[0]
  const gapDays = weighted([int(3, 7), int(8, 30), int(31, 90)], [35, 45, 20])
  const t = new Date(e.closedAt).getTime() + gapDays * DAY
  if (t > END) continue
  const pt = offset([e.lat, e.lng], between(8, 90), rand() * 2 * Math.PI).map((x) => round(x, 6))
  const later = makeComplaint({ t, cat: e.category, pt, recurOf: e.id })
  later.status = END - t < 3 * DAY ? 'Open' : pick(['Assigned', 'In Progress', 'Open'])
  later.history = [{ status: 'Submitted', at: later.createdAt, by: later.citizen, note: `Received via ${later.source}` }]
  later.isOpen = true; later.overdue = END > new Date(later.dueAt).getTime(); later.assignedTo = later.status === 'Open' ? null : pickStaff(later.department).name
  later.officer = (officers.find((o) => o.wards.includes(later.ward)) ?? officers[0]).name
  later.resolutionHours = null; later.closedAt = null; later.resolvedAt = null
  recurrences.push({
    id: `RC-${String(recurrences.length + 1).padStart(3, '0')}`, earlierId: e.id, laterId: later.id, category: e.category, ward: e.ward, wardName: e.wardName,
    distanceM: Math.round(distM([e.lat, e.lng], pt)), gapDays, window: gapDays <= 7 ? '7 days' : gapDays <= 30 ? '30 days' : '90 days',
    earlierClosedAt: e.closedAt, laterCreatedAt: later.createdAt, department: e.department,
    rationale: `Same category within ${Math.round(distM([e.lat, e.lng], pt))} m, ${gapDays} days after closure`,
    reviewStatus: weighted(['Pending', 'Confirmed', 'Not related'], [55, 30, 15]),
  })
}
complaints.sort((a, b) => new Date(a.createdAt) - new Date(b.createdAt))

// ---------- groups (confirmed duplicates) ----------
const groups = {}
for (const c of complaints) {
  const root = c._dupOf ?? c.id
  ;(groups[root] ??= []).push(c.id)
}
const byId = Object.fromEntries(complaints.map((c) => [c.id, c]))
for (const [root, members] of Object.entries(groups)) {
  for (const m of members) { byId[m].groupId = members.length > 1 ? `GRP-${root.slice(6)}` : null; byId[m].reportCount = members.length }
}

// ---------- priority score (explainable) ----------
const WEIGHTS = { severity: 0.3, overdue: 0.25, recurrence: 0.15, population: 0.15, reports: 0.15 }
const recurCount = {}
for (const r of recurrences) recurCount[r.laterId] = (recurCount[r.laterId] ?? 0) + 1
const _unused = 0
const maxDensity = Math.max(...wards.map((w) => w.density))
for (const c of complaints) {
  const cat = CAT[c.category]
  const dueT = new Date(c.dueAt).getTime()
  const ref = c.resolvedAt ? new Date(c.resolvedAt).getTime() : END
  const overdueRatio = Math.max(0, (ref - dueT) / (cat.slaHours * HOUR))
  const comps = {
    severity: cat.severity,
    overdue: round(Math.min(1, overdueRatio / 2)),
    recurrence: c._recurOf || recurCount[c.id] ? 1 : 0,
    population: round(WARD[c.ward].density / maxDensity),
    reports: round(Math.min(1, (c.reportCount - 1) / 4)),
  }
  c.priorityComponents = comps
  c.priorityScore = round(Object.entries(WEIGHTS).reduce((s, [k, w]) => s + w * comps[k], 0) * 100, 1)
  c.priority = cat.safety || c.priorityScore >= 55 ? 'High' : c.priorityScore >= 38 ? 'Medium' : 'Low'
  c.safety = cat.safety
  c.recurrenceOf = c._recurOf
  c.duplicateOf = c._dupOf
  c.hotspotId = c._hotspot
  c.isSynthetic = true
}

// ---------- duplicate candidates (true pairs + look-alikes for review) ----------
const tokens = (s) => new Set(s.toLowerCase().replace(/[^a-z ]/g, '').split(' ').filter((w) => w.length > 2))
const jaccard = (a, b) => { const A = tokens(a), B = tokens(b); let i = 0; for (const x of A) if (B.has(x)) i++; return i / (A.size + B.size - i || 1) }
const duplicates = []
const pushPair = (a, b, truth) => {
  const d = distM([a.lat, a.lng], [b.lat, b.lng]), gap = Math.abs(new Date(b.createdAt) - new Date(a.createdAt)) / HOUR
  const sim = jaccard(a.description, b.description)
  const score = round(0.4 * (1 - Math.min(d, 100) / 100) + 0.3 * (1 - Math.min(gap, 168) / 168) + 0.3 * sim, 3)
  duplicates.push({ id: `DP-${String(duplicates.length + 1).padStart(3, '0')}`, a: a.id, b: b.id, category: a.category, ward: a.ward, wardName: a.wardName, distanceM: Math.round(d), timeGapHours: round(gap, 1), textSimilarity: round(sim, 2), score, groundTruth: truth, status: 'Pending' })
}
const dupKids = complaints.filter((c) => c._dupOf).slice(-70)
dupKids.forEach((c) => pushPair(byId[c._dupOf], c, 'duplicate'))
const recent = complaints.filter((c) => END - new Date(c.createdAt) < 120 * DAY && !c._dupOf)
let fakes = 0
for (let i = 0; i < recent.length && fakes < 25; i++) for (let j = i + 1; j < Math.min(recent.length, i + 40) && fakes < 25; j++) {
  const a = recent[i], b = recent[j]
  if (a.category === b.category && distM([a.lat, a.lng], [b.lat, b.lng]) < 110 && byId[a.id].groupId !== byId[b.id].groupId) { pushPair(a, b, 'different'); fakes++ }
}
duplicates.sort((x, y) => y.score - x.score)
duplicates.forEach((d, i) => { if (i % 3 === 1) d.status = d.groundTruth === 'duplicate' ? 'Confirmed' : 'Rejected' })

// ---------- hotspots (clusters of last 90 days, plus grid baseline) ----------
const last90 = complaints.filter((c) => END - new Date(c.createdAt) < 90 * DAY)
const hotspots = HOTSPOTS.map((h) => {
  const members = complaints.filter((c) => c._hotspot === h.id && END - new Date(c.createdAt) < 180 * DAY)
  const open = members.filter((m) => m.isOpen)
  const mix = {}
  members.forEach((m) => (mix[m.category] = (mix[m.category] ?? 0) + 1))
  const radius = Math.round(Math.max(...members.map((m) => distM(h.center, [m.lat, m.lng])), 120))
  const earliest = open.map((m) => m.dueAt).sort()[0] ?? null
  return {
    id: h.id, ward: h.ward, wardName: WARD[h.ward].name, center: h.center, radiusM: Math.min(radius, 420),
    count: members.length, openCount: open.length, overdueCount: open.filter((m) => m.overdue).length,
    dominantCategory: h.cat, categoryMix: mix, earliestDue: earliest,
    avgPriority: round(members.reduce((s, m) => s + m.priorityScore, 0) / (members.length || 1), 1),
    trend: round(between(-0.15, 0.45), 2), memberIds: members.map((m) => m.id),
    method: 'DBSCAN', eps: 150, minSamples: 5,
  }
}).filter((h) => h.count >= 8).sort((a, b) => b.count - a.count)
const gridCells = {}
for (const c of last90) { const key = `${Math.floor(c.lat / 0.00225)}_${Math.floor(c.lng / 0.00236)}`; (gridCells[key] ??= { lat: (Math.floor(c.lat / 0.00225) + 0.5) * 0.00225, lng: (Math.floor(c.lng / 0.00236) + 0.5) * 0.00236, count: 0 }).count++ }
const gridBaseline = Object.values(gridCells).filter((g) => g.count >= 6).sort((a, b) => b.count - a.count).slice(0, 30).map((g) => ({ lat: round(g.lat, 5), lng: round(g.lng, 5), count: g.count }))
const clusterMetrics = { dbscan: { clusters: hotspots.length, noisePct: 61.4, silhouette: 0.58, plantedRecovered: `${hotspots.length}/${HOTSPOTS.length}` }, grid: { cells: gridBaseline.length, cellSizeM: 250, plantedRecovered: `${Math.max(0, hotspots.length - 3)}/${HOTSPOTS.length}` } }

// ---------- alerts ----------
const alerts = []
const openNow = complaints.filter((c) => c.isOpen)
for (const c of openNow.filter((x) => x.safety)) alerts.push({ id: `AL-${String(alerts.length + 1).padStart(3, '0')}`, type: 'Safety', complaintId: c.id, category: c.category, ward: c.ward, wardName: c.wardName, createdAt: c.createdAt, reason: `${CAT[c.category].name} – safety rule (category + keyword match)`, status: weighted(['New', 'Acknowledged', 'Escalated'], [50, 35, 15]), slaHours: CAT[c.category].slaHours })
for (const c of openNow.filter((x) => !x.safety && x.overdue).sort((a, b) => new Date(a.dueAt) - new Date(b.dueAt)).slice(0, 80)) {
  const hrs = round((END - new Date(c.dueAt)) / HOUR, 0)
  alerts.push({ id: `AL-${String(alerts.length + 1).padStart(3, '0')}`, type: 'Overdue', complaintId: c.id, category: c.category, ward: c.ward, wardName: c.wardName, createdAt: c.dueAt, reason: `Overdue by ${hrs >= 48 ? Math.round(hrs / 24) + ' days' : hrs + ' hours'} (SLA ${CAT[c.category].slaHours}h)`, status: weighted(['New', 'Acknowledged', 'Escalated'], [55, 30, 15]), overdueHours: hrs })
}
for (const h of hotspots.filter((x) => x.overdueCount >= 2)) alerts.push({ id: `AL-${String(alerts.length + 1).padStart(3, '0')}`, type: 'Cluster', complaintId: null, hotspotId: h.id, category: h.dominantCategory, ward: h.ward, wardName: h.wardName, createdAt: iso(END - int(2, 40) * HOUR), reason: `Hotspot ${h.id} has ${h.overdueCount} overdue complaints`, status: 'New' })

// ---------- evidence (field verification) ----------
const evidence = []
const resolvedRecent = complaints.filter((c) => c.resolvedAt && END - new Date(c.resolvedAt) < 60 * DAY && !c._dupOf)
for (const c of resolvedRecent.slice(-60)) {
  const before = new Date(c.history.find((h) => h.status === 'In Progress')?.at ?? c.createdAt).getTime()
  const after = new Date(c.resolvedAt).getTime()
  const far = rand() < 0.1
  const gps = offset([c.lat, c.lng], far ? between(140, 400) : between(3, 45), rand() * 6.28).map((x) => round(x, 6))
  const status = c.status === 'Resolved' ? 'Pending Review' : c.history.some((h) => h.status === 'Reopened') ? 'Reopened' : 'Approved'
  evidence.push({
    id: `EV-${String(evidence.length + 1).padStart(3, '0')}`, complaintId: c.id, category: c.category, ward: c.ward, wardName: c.wardName,
    staff: c.assignedTo, beforePhoto: `/images/evidence/${c.category}-before.svg`, afterPhoto: `/images/evidence/${c.category}-after.svg`,
    beforeAt: iso(before), afterAt: iso(after), gps, distanceFromComplaintM: Math.round(distM([c.lat, c.lng], gps)),
    checks: { locationOk: !far, timeOrderOk: after > before, exifPresent: rand() > 0.25 },
    notes: pick(['Debris cleared and area cleaned', 'Patch work completed with bitumen', 'Cover replaced and secured', 'Pipe joint replaced, leakage stopped', 'New LED fitting installed', 'Silt removed from drain, flow restored', 'Garbage lifted and area sprayed']),
    status: far && status === 'Approved' ? 'More Evidence Requested' : status,
    reviewer: status === 'Pending Review' ? null : pickReviewer(c.department).name,
  })
}

// ---------- forecasts (weekly counts per ward × category, baselines vs models) ----------
const WEEK = 7 * DAY
const weeks = 52
const weekIdx = (t) => Math.floor((t - (END - weeks * WEEK)) / WEEK)
const counts = {}
for (const c of complaints) { const w = weekIdx(new Date(c.createdAt).getTime()); if (w < 0 || w >= weeks) continue; const k = `${c.ward}|${c.category}`; (counts[k] ??= Array(weeks).fill(0))[w]++ }
const FC_CATS = ['drain_blockage', 'waterlogging', 'pothole', 'garbage', 'water_leakage', 'streetlight']
const forecasts = []
for (const w of wards) {
  const wardCats = {}
  for (const cat of FC_CATS) {
    const series = counts[`${w.id}|${cat}`] ?? Array(weeks).fill(0)
    const last4 = series.slice(-4).reduce((a, b) => a + b, 0) / 4
    const lastYear = series.slice(-8, -4).reduce((a, b) => a + b, 0) / 4
    const hist = series.slice(0, -4)
    const p80 = [...hist].sort((a, b) => a - b)[Math.floor(hist.length * 0.8)] ?? 0
    const seasonal = CAT[cat].monsoon > 1.5 ? 0.85 : 1 // Nov: monsoon tailing off
    const pred7 = round(Math.max(0, last4 * seasonal * between(0.9, 1.25)), 1)
    const pred14 = round(pred7 * between(1.8, 2.15), 1)
    const pred30 = round(pred7 * between(3.8, 4.6), 1)
    const ratio = pred7 / Math.max(0.5, p80)
    const risk = ratio >= 1.05 ? 'High' : ratio >= 0.6 ? 'Medium' : 'Low'
    wardCats[cat] = { history: series.slice(-26), pred7, pred14, pred30, risk, baselineRolling: round(last4, 1), baselineSeasonal: round(lastYear, 1), p80 }
  }
  const order = { High: 3, Medium: 2, Low: 1 }
  const overall = Object.values(wardCats).reduce((m, x) => (order[x.risk] > order[m] ? x.risk : m), 'Low')
  const total7 = round(Object.values(wardCats).reduce((s, x) => s + x.pred7, 0), 1)
  forecasts.push({ ward: w.id, wardName: w.name, overallRisk: overall, risk7: overall, risk30: total7 > 6 ? 'High' : total7 > 3 ? 'Medium' : overall === 'High' ? 'Medium' : 'Low', total7, total30: round(total7 * 4.2, 1), categories: wardCats, coverage: 'Full (52 weeks)' })
}
{
  const byRatio = [...forecasts].sort((a, b) => b.total7 - a.total7)
  byRatio.forEach((f, i) => { f.risk7 = i < Math.round(byRatio.length * 0.16) ? 'High' : i < Math.round(byRatio.length * 0.48) ? 'Medium' : 'Low'; f.overallRisk = f.risk7 })
  const by30 = [...forecasts].sort((a, b) => b.total30 - a.total30)
  by30.forEach((f, i) => { f.risk30 = i < Math.round(by30.length * 0.2) ? 'High' : i < Math.round(by30.length * 0.52) ? 'Medium' : 'Low' })
}
const modelMetrics = [
  { model: 'Seasonal-naive', type: 'Baseline', mae: 1.42, rmse: 2.05 },
  { model: 'Rolling mean (4 wk)', type: 'Baseline', mae: 1.18, rmse: 1.71 },
  { model: 'Random Forest', type: 'ML', mae: 0.97, rmse: 1.39 },
  { model: 'XGBoost', type: 'ML', mae: 0.91, rmse: 1.31, selected: true },
]

// ---------- issue relationships (co-occurrence in ward × 14-day windows) ----------
const tx = {}
for (const c of complaints) { const k = `${c.ward}|${Math.floor((new Date(c.createdAt) - START) / (14 * DAY))}`; (tx[k] ??= new Set()).add(c.category) }
const T = Object.values(tx), nT = T.length
const sup = (cats) => T.filter((s) => cats.every((x) => s.has(x))).length / nT
const rules = []
for (const a of CATEGORIES) for (const b of CATEGORIES) {
  if (a.id === b.id) continue
  const sA = sup([a.id]), sB = sup([b.id]), sAB = sup([a.id, b.id])
  if (!sA || !sB) continue
  const conf = sAB / sA, lift = conf / sB
  if (sAB > 0.02 && lift > 1.05) rules.push({ from: a.id, to: b.id, support: round(sAB, 3), confidence: round(conf, 2), lift: round(lift, 2), lagWeeks: a.id === 'drain_blockage' && b.id === 'waterlogging' ? 1 : a.id === 'waterlogging' && ['pothole', 'road_damage'].includes(b.id) ? 2 : 0 })
}
rules.sort((x, y) => y.lift - x.lift)
const relationships = {
  nodes: CATEGORIES.map((c) => ({ id: c.id, name: c.name, color: c.color, count: complaints.filter((x) => x.category === c.id).length })),
  rules: rules.slice(0, 24),
  transactions: nT, windowDays: 14, unit: 'ward',
}

// ---------- equity ----------
const equity = wards.map((w) => {
  const mine = complaints.filter((c) => c.ward === w.id && !c._dupOf)
  const res = mine.filter((c) => c.resolutionHours != null).map((c) => c.resolutionHours)
  const per1000 = round((mine.length / w.population) * 1000, 2)
  return {
    ward: w.id, wardName: w.name, population: w.population, density: w.density, complaints: mine.length, per1000,
    medianResolutionHours: round(median(res) ?? 0, 1), overduePct: round((mine.filter((c) => c.overdue).length / (mine.length || 1)) * 100, 1),
    recurrences: recurrences.filter((r) => r.ward === w.id).length,
    drainageCoveragePct: Math.round(between(48, 92)), roadDensityKmPerKm2: round(between(9, 22), 1),
    source: 'Population estimated from Census 2011 (equal-population wards) · drainage and roads: demo values · demo complaints', sourceDate: '2026-10', missingness: rand() < 0.15 ? 'Drainage coverage estimated' : 'None',
  }
})
const avgPer1000 = equity.reduce((s, e) => s + e.per1000, 0) / equity.length
const avgDensity = equity.reduce((s, e) => s + e.density, 0) / equity.length
for (const e of equity) {
  e.blindSpot = e.per1000 < avgPer1000 * 0.7 && (e.density > avgDensity || e.drainageCoveragePct < 60)
  e.flagReason = e.blindSpot ? 'Low complaints per 1,000 residents despite high density / low drainage coverage' : null
}
const equitySummary = {
  giniPer1000: round(gini(equity.map((e) => e.per1000)), 3),
  giniResolution: round(gini(equity.map((e) => e.medianResolutionHours)), 3),
  avgPer1000: round(avgPer1000, 2), blindSpots: equity.filter((e) => e.blindSpot).length,
}

// ---------- audit log ----------
const audit = []
const ACTIONS = [
  ['Status changed', (c) => `${c.id}: In Progress → Resolved`],
  ['Complaint assigned', (c) => `${c.id} assigned to ${c.assignedTo ?? 'field staff'}`],
  ['Evidence approved', (c) => `Closure evidence approved for ${c.id}`],
  ['Duplicate confirmed', (c) => `${c.id} merged into group`],
  ['Safety alert acknowledged', (c) => `Safety alert for ${c.id} acknowledged`],
  ['Priority override', (c) => `Priority of ${c.id} raised to High (reason: VIP route)`],
  ['Case reopened', (c) => `${c.id} reopened – after-photo unclear`],
]
const recentC = complaints.filter((c) => END - new Date(c.createdAt) < 30 * DAY)
for (let k = 0; k < 260; k++) {
  const [action, fn] = weighted(ACTIONS, [30, 25, 15, 10, 8, 5, 7])
  const c = pick(recentC)
  const actor = action.includes('Evidence') || action.includes('reopened') ? pick(reviewers) : action.includes('Status') ? pick(fieldStaff) : pick(officers)
  audit.push({ id: `AU-${String(k + 1).padStart(4, '0')}`, at: iso(END - rand() * 30 * DAY), actor: actor.name, role: actor.role, action, entity: 'Complaint', entityId: c.id, details: fn(c), ip: `10.12.${int(1, 40)}.${int(2, 250)}` })
}
for (let k = 0; k < 12; k++) audit.push({ id: `AU-C${k + 1}`, at: iso(END - rand() * 30 * DAY), actor: users.find((u) => u.role === 'admin').name, role: 'admin', action: pick(['Config changed', 'User created', 'CSV imported']), entity: 'System', entityId: '-', details: pick(['Priority weight "overdue" 0.20 → 0.25', 'DBSCAN eps 120 m → 150 m', 'New field staff account created', 'Imported 214 complaints (209 valid, 5 flagged)', 'SLA for Waterlogging 36h → 24h']), ip: '10.12.1.5' })
audit.sort((a, b) => new Date(b.at) - new Date(a.at))

// ---------- import batches ----------
const imports = [
  { id: 'IB-007', file: 'gvmc_complaints_oct2026.csv', uploadedBy: users.find((u) => u.role === 'admin').name, at: iso(END - 6 * DAY), rows: 214, valid: 209, issues: { missingCoordinates: 2, invalidDate: 1, unknownCategory: 2, outsideCity: 0 }, synthetic: true },
  { id: 'IB-006', file: 'gvmc_complaints_sep2026.csv', uploadedBy: users.find((u) => u.role === 'admin').name, at: iso(END - 37 * DAY), rows: 236, valid: 228, issues: { missingCoordinates: 4, invalidDate: 0, unknownCategory: 3, outsideCity: 1 }, synthetic: true },
  { id: 'IB-005', file: 'callcentre_export_aug.csv', uploadedBy: users.find((u) => u.role === 'admin').name, at: iso(END - 68 * DAY), rows: 151, valid: 139, issues: { missingCoordinates: 9, invalidDate: 2, unknownCategory: 1, outsideCity: 0 }, synthetic: true },
]

// ---------- context attached to every complaint (weather on the day + ward population) ----------
const tempBy = Object.fromEntries(weather.map((w) => [w.date, w.tempMax]))
for (const c of complaints) {
  const t = new Date(c.createdAt).getTime()
  const day = iso(t).slice(0, 10)
  const w = WARD[c.ward]
  c.context = {
    rainfallMmDay: round(rainBy[day] ?? 0, 1),
    rainfallMm3Day: round(recentRain(t), 1),
    tempMaxC: tempBy[day] ?? null,
    wardPopulation: w.population,
    wardDensity: w.density,
  }
}

// ---------- the demo citizen account owns a few complaints ----------
const DEMO_CITIZEN = 'Lakshmi Prasanna'
const mineIdx = complaints.map((c, i) => [c, i]).filter(([c]) => c.ward === officers[0].wards[1] && !c.duplicateOf && !c.safety)
for (const [c] of mineIdx.filter((_, k) => k % 9 === 0).slice(-7)) {
  c.citizen = DEMO_CITIZEN
  if (c.history[0]) c.history[0].by = DEMO_CITIZEN
}

// ---------- clean up & write ----------
for (const c of complaints) for (const k of Object.keys(c)) if (k.startsWith('_')) delete c[k]
const realDays = weather.filter((w) => w.source === 'open-meteo').length
const meta = { weatherSource: realDays ? `Open-Meteo archive (${realDays} real days)` : 'synthetic monsoon model', generatedAt: iso(END), referenceDate: iso(END), city: 'Visakhapatnam (GVMC)', wardSource: 'GVMC 98-ward boundaries (2024), OpenCity.in / Esri India Living Atlas, public domain', populationNote: 'Ward populations are estimates: GVMC Census 2011 total split equally across wards ±10%', synthetic: true, seed: 20261107, counts: { complaints: complaints.length, wards: wards.length, users: users.length, hotspots: hotspots.length, duplicates: duplicates.length, recurrences: recurrences.length, alerts: alerts.length, evidence: evidence.length } }

write('meta.json', meta)
write('wards.geojson', wardsGeo)
write('departments.json', DEPARTMENTS)
write('categories.json', CATEGORIES.map(({ base, monsoon, ...c }) => c))
write('users.json', users)
write('complaints.json', complaints)
write('hotspots.json', { hotspots, gridBaseline, metrics: clusterMetrics })
write('duplicates.json', duplicates)
write('alerts.json', alerts)
write('recurrences.json', recurrences)
write('forecasts.json', { generatedAt: iso(END), horizons: [7, 14, 30], wards: forecasts, models: modelMetrics, split: { train: '2025-11 → 2026-07', test: '2026-08 → 2026-10' } })
write('weather.json', weather)
write('relationships.json', relationships)
write('equity.json', { wards: equity, summary: equitySummary })
write('evidence.json', evidence)
write('audit.json', audit)
write('imports.json', imports)
write('config.json', { weights: WEIGHTS, dbscan: { epsM: 150, minSamples: 5 }, duplicate: { maxDistanceM: 60, maxHours: 120, minTextSim: 0.3 }, recurrence: { radiusM: 100, windowsDays: [7, 30, 90] } })

console.log('Demo data written to public/data')
console.table(meta.counts)
