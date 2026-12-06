import { appNow, apiGet, isLive, load } from './api'
import { getComplaints } from './complaintService'
import { queryFor } from './liveComplaints'
import { getLookups } from './referenceService'
import { getWards } from './geoService'

// Live mode: the same numbers are computed by the database (/api/analytics/...), with the same filters.
const live = (path, filters) => apiGet(`/api/analytics/${path}/?${queryFor(filters)}`)

const median = (a) => { if (!a.length) return 0; const s = [...a].sort((x, y) => x - y); const m = s.length >> 1; return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2 }
const pct = (a, b) => (b ? Math.round((a / b) * 1000) / 10 : 0)

export async function getKpis(filters = {}) {
  if (isLive) return live('kpis', filters)
  const [list, forecasts] = await Promise.all([getComplaints(filters), load('forecasts.json')])
  const real = list.filter((c) => c.status !== 'Merged')
  const open = real.filter((c) => c.isOpen)
  const resolved = real.filter((c) => ['Resolved', 'Closed'].includes(c.status))
  const groups = new Set(list.filter((c) => c.groupId).map((c) => c.groupId))
  const res = resolved.map((c) => c.resolutionHours).filter((x) => x != null)
  return {
    total: list.length,
    open: open.length,
    resolved: resolved.length,
    overdueOpen: open.filter((c) => c.overdue).length,
    overduePct: pct(real.filter((c) => c.overdue).length, real.length),
    safetyOpen: open.filter((c) => c.safety).length,
    relatedGroups: groups.size,
    highRiskWards: forecasts.wards.filter((w) => w.risk7 === 'High').length,
    medianResolutionHours: Math.round(median(res)),
  }
}

export async function getMonthlyTrend(filters = {}) {
  if (isLive) return live('trend', { ...filters, days: undefined })
  const list = await getComplaints({ ...filters, days: undefined })
  const map = {}
  for (const c of list) {
    const k = c.createdAt.slice(0, 7)
    map[k] ??= { month: k, received: 0, resolved: 0, overdue: 0 }
    map[k].received++
    if (c.resolvedAt) map[k].resolved++
    if (c.overdue) map[k].overdue++
  }
  return Object.values(map).sort((a, b) => a.month.localeCompare(b.month))
}

export async function getByCategory(filters = {}) {
  if (isLive) return live('by-category', filters)
  const [list, { categories }] = await Promise.all([getComplaints(filters), getLookups()])
  return categories.map((cat) => {
    const mine = list.filter((c) => c.category === cat.id)
    return { id: cat.id, name: cat.name, color: cat.color, count: mine.length, open: mine.filter((c) => c.isOpen).length }
  }).sort((a, b) => b.count - a.count)
}

export async function getByWard(filters = {}) {
  if (isLive) return live('by-ward', { ...filters, ward: undefined })
  const [list, wards] = await Promise.all([getComplaints({ ...filters, ward: undefined }), getWards()])
  return wards.map((w) => {
    const mine = list.filter((c) => c.ward === w.id && c.status !== 'Merged')
    const res = mine.map((c) => c.resolutionHours).filter((x) => x != null)
    return {
      ward: w.id, name: w.name, population: w.population, count: mine.length, open: mine.filter((c) => c.isOpen).length,
      overduePct: pct(mine.filter((c) => c.overdue).length, mine.length), medianResolutionHours: Math.round(median(res)),
    }
  })
}

export async function getByDepartment(filters = {}) {
  if (isLive) return live('by-department', filters)
  const [list, { departments }] = await Promise.all([getComplaints(filters), getLookups()])
  return departments.map((d) => {
    const mine = list.filter((c) => c.department === d.id && c.status !== 'Merged')
    const res = mine.map((c) => c.resolutionHours).filter((x) => x != null)
    return {
      id: d.id, name: d.name, head: d.head, count: mine.length, open: mine.filter((c) => c.isOpen).length,
      overdueOpen: mine.filter((c) => c.isOpen && c.overdue).length, overduePct: pct(mine.filter((c) => c.overdue).length, mine.length),
      medianResolutionHours: Math.round(median(res)),
    }
  })
}

export const referenceNow = () => appNow()
