// Downloads REAL daily weather for Visakhapatnam from the Open-Meteo historical archive (ERA5 reanalysis).
// Free, no API key. Needs internet.  Run: npm run fetch-weather
// Output: data/raw/open-meteo-visakhapatnam.json  → used automatically by `npm run generate-data`

import fs from 'node:fs'

const LAT = 17.6868, LNG = 83.2185 // Visakhapatnam
const end = new Date('2026-11-07'), start = new Date(end.getTime() - 366 * 864e5)
const d = (x) => x.toISOString().slice(0, 10)
const url = `https://archive-api.open-meteo.com/v1/archive?latitude=${LAT}&longitude=${LNG}&start_date=${d(start)}&end_date=${d(end)}&daily=precipitation_sum,temperature_2m_max&timezone=Asia%2FKolkata`

console.log('Fetching', url)
const res = await fetch(url)
if (!res.ok) { console.error('Open-Meteo request failed:', res.status, await res.text()); process.exit(1) }
const json = await res.json()
const days = json.daily.time.map((t, i) => ({ date: t, rainfallMm: json.daily.precipitation_sum[i], tempMax: json.daily.temperature_2m_max[i] })).filter((x) => x.rainfallMm != null)
fs.mkdirSync('data/raw', { recursive: true })
fs.writeFileSync('data/raw/open-meteo-visakhapatnam.json', JSON.stringify({ source: 'Open-Meteo Historical Weather API (ERA5)', url, fetchedAt: new Date().toISOString(), latitude: LAT, longitude: LNG, days }, null, 1))
const total = days.reduce((s, x) => s + x.rainfallMm, 0)
console.log(`Saved ${days.length} days (${d(start)} → ${days.at(-1).date}), total rainfall ${Math.round(total)} mm`)
console.log('Now run: npm run generate-data && npm run export-dataset')
