import { apiFetch, apiGet, apiPost, isLive, load, readChanges, writeChanges } from './api'
import { clearComplaintCache } from './liveComplaints'

// Live mode: hotspots, alerts, duplicate pairs and recommended actions (B4), evidence and repeat
// complaints (B5) and ward forecasts (B6) come from the API.
// Public home page: counts per ward and hotspot areas, no sign-in (live and production)
export const getPublicSummary = () => apiFetch('/api/public/summary/', { auth: false })
export const getHotspots = () => (isLive ? apiGet('/api/hotspots/') : load('hotspots.json'))
export const getRecurrences = () => withReviews('recurrences.json')
export const getForecasts = () => (isLive ? apiGet('/api/forecasts/') : load('forecasts.json'))
export const getWeather = () => load('weather.json')
export const getRelationships = () => (isLive ? apiGet('/api/analytics/relationships/') : load('relationships.json'))
export const getEquity = () => (isLive ? apiGet('/api/analytics/equity/') : load('equity.json'))

// Live mode: the server runs the simulator (same results as src/utils/simulator.js) with a real ILP solver.
export const runSimulationOnServer = (params) => apiPost('/api/simulation/run/', params)

const LIVE_LISTS = {
  'alerts.json': '/api/alerts/',
  'duplicates.json': '/api/duplicates/',
  'evidence.json': '/api/evidence/',
  'recurrences.json': '/api/recurrences/',
}

// Review decisions made on screen are shown at once (kept in this tab) while the server saves them.
async function withReviews(file) {
  const list = isLive && LIVE_LISTS[file] ? await apiGet(LIVE_LISTS[file]) : await load(file)
  const { reviews, evidence } = readChanges()
  const all = file === 'evidence.json' && !isLive ? [...evidence, ...list] : list
  return all.map((x) => (reviews[x.id] ? { ...x, ...reviews[x.id] } : x))
}

// Field staff upload. Live: the original photo files go to the server, which reads their camera time and
// GPS, runs the checks and moves the job to Resolved. Demo: stores the record in this tab for review.
export async function addEvidence({ beforeFile, afterFile, ...record }) {
  if (isLive) {
    const form = new FormData()
    form.append('complaint', record.complaintId)
    form.append('before_photo', beforeFile ?? await (await fetch(record.beforePhoto)).blob(), 'before.jpg')
    form.append('after_photo', afterFile ?? await (await fetch(record.afterPhoto)).blob(), 'after.jpg')
    if (record.beforeAt) form.append('before_at', record.beforeAt)
    if (record.afterAt) form.append('after_at', record.afterAt)
    if (record.gps) { form.append('gps_lat', String(record.gps[0])); form.append('gps_lng', String(record.gps[1])) }
    if (record.notes) form.append('notes', record.notes)
    try {
      const ev = await apiFetch('/api/evidence/', { method: 'POST', body: form })
      clearComplaintCache()
      return ev
    } catch (err) {
      window.dispatchEvent(new CustomEvent('civicpulse:error', { detail: err.message }))
      throw err
    }
  }
  const ch = readChanges()
  const id = `EV-N${String(ch.evidence.length + 1).padStart(2, '0')}`
  const ev = { id, status: 'Pending Review', reviewer: null, ...record }
  ch.evidence.unshift(ev)
  writeChanges(ch)
  return ev
}
export const getDuplicates = () => withReviews('duplicates.json')
export const getEvidence = () => withReviews('evidence.json')
export const getAlerts = () => withReviews('alerts.json')

function keepLocally(id, patch) {
  const ch = readChanges()
  ch.reviews[id] = { ...(ch.reviews[id] ?? {}), ...patch }
  writeChanges(ch)
}
function forgetLocally(id) {
  const ch = readChanges()
  delete ch.reviews[id]
  writeChanges(ch)
}

// Resolves to true when the decision is saved (demo: always), false when the server refused it.
export function saveReview(id, patch) {
  keepLocally(id, patch)
  if (!isLive) return Promise.resolve(true)
  const [path, body] = id.startsWith('AL-') ? [`/api/alerts/${id}/action/`, { status: patch.status }]
    : id.startsWith('DP-') ? [`/api/duplicates/${id}/review/`, { decision: patch.status }]
      : id.startsWith('EV-') ? [`/api/evidence/${id}/decision/`, { decision: patch.status, comment: patch.comment ?? '' }]
        : id.startsWith('RC-') ? [`/api/recurrences/${id}/review/`, { decision: patch.reviewStatus }]
          : [null, null]
  if (!path) return Promise.resolve(true)
  return apiPost(path, body)
    .then(() => { forgetLocally(id); clearComplaintCache(); return true }) // the server now holds the decision
    .catch((err) => {
      forgetLocally(id)
      window.dispatchEvent(new CustomEvent('civicpulse:error', { detail: err.message }))
      return false
    })
}

// ---- Ward risk panel: last 12 weeks of actual counts + next 4 weeks forecast ----
export async function getWardForecast(wardId) {
  const fc = await getForecasts()
  const w = fc.wards.find((x) => x.ward === Number(wardId)) ?? fc.wards[0]
  const cats = Object.entries(w.categories)
  const weeks = 12
  const hist = Array.from({ length: weeks }, (_, i) => cats.reduce((s, [, c]) => s + c.history[c.history.length - weeks + i], 0))
  const series = hist.map((v, i) => ({ week: `W-${weeks - i}`, actual: v, forecast: null }))
  series[series.length - 1].forecast = hist.at(-1)
  const growth = [1, 1.08, 1.02, 0.96]
  growth.forEach((g, i) => series.push({ week: `W+${i + 1}`, actual: null, forecast: Math.round(w.total7 * g * 10) / 10 }))
  const topIssues = cats
    .map(([id, c]) => ({ id, recent: c.history.slice(-13).reduce((a, b) => a + b, 0), pred7: c.pred7, risk: c.risk }))
    .sort((a, b) => b.recent - a.recent)
  return { ward: w, series, topIssues }
}

// ---- Recommended actions: simple, explainable rules over the analytical outputs ----
const ACTION_TEXT = {
  drain_blockage: 'Pre-monsoon desilting of side drains',
  waterlogging: 'Preventive drain inspection before forecast rain',
  pothole: 'Schedule pothole patching drive',
  road_damage: 'Road condition survey and patch repair',
  garbage: 'Add an extra garbage collection trip',
  water_leakage: 'Pipeline leak inspection along main line',
  streetlight: 'Streetlight circuit check',
}

export async function getRecommendedActions({ ward } = {}) {
  if (isLive) return apiGet(`/api/analytics/actions/${ward && ward !== 'all' ? `?ward=${ward}` : ''}`)
  const [fc, hs, alerts, rec] = await Promise.all([getForecasts(), getHotspots(), getAlerts(), getRecurrences()])
  const actions = []
  for (const w of fc.wards.filter((x) => x.risk7 === 'High')) {
    const [cat, c] = Object.entries(w.categories).sort((a, b) => b[1].pred7 - a[1].pred7)[0]
    actions.push({ priority: 'High', type: 'Forecast', ward: w.ward, wardName: w.wardName, category: cat, action: ACTION_TEXT[cat] ?? 'Preventive inspection', reason: `7-day forecast ${c.pred7} reports vs usual ${c.p80} (80th pct.)` })
  }
  for (const h of hs.hotspots.filter((x) => x.overdueCount >= 2)) {
    actions.push({ priority: h.overdueCount >= 4 ? 'High' : 'Medium', type: 'Hotspot', ward: h.ward, wardName: h.wardName, category: h.dominantCategory, action: `Clear overdue backlog in hotspot ${h.id}`, reason: `${h.overdueCount} overdue of ${h.openCount} open in cluster of ${h.count}` })
  }
  for (const a of alerts.filter((x) => x.type === 'Safety' && ['New', 'Acknowledged'].includes(x.status)).slice(0, 3)) {
    actions.push({ priority: 'Critical', type: 'Safety', ward: a.ward, wardName: a.wardName, category: a.category, action: 'Dispatch emergency crew and barricade site', reason: a.reason })
  }
  const recentRec = rec.filter((r) => r.reviewStatus === 'Pending').slice(-3)
  for (const r of recentRec) {
    actions.push({ priority: 'Medium', type: 'Recurrence', ward: r.ward, wardName: r.wardName, category: r.category, action: `Quality check of earlier repair (${r.earlierId})`, reason: `Reported again ${r.gapDays} days after closure, ${r.distanceM} m away` })
  }
  const order = { Critical: 0, High: 1, Medium: 2, Low: 3 }
  return actions
    .filter((a) => !ward || ward === 'all' || a.ward === Number(ward))
    .sort((a, b) => order[a.priority] - order[b.priority])
}
