// Live-mode versions of the complaint functions: same arguments and return shapes as the demo versions,
// but backed by the Django API (phase B3). complaintService.js picks these when isLive is true.
import { apiDownload, apiFetch, apiGet, apiPost, appNow } from './api'

// Several widgets on one screen ask for the same list at once; share one request for a few seconds.
const memo = new Map()
const TTL_MS = 5000
export const clearComplaintCache = () => memo.clear()

function fail(err) {
  window.dispatchEvent(new CustomEvent('civicpulse:error', { detail: err.message }))
  throw err
}

export function queryFor(f = {}) {
  const q = new URLSearchParams({ page_size: '10000' })
  const set = (key, value) => { if (value !== undefined && value !== null && value !== '' && value !== 'all') q.set(key, String(value)) }
  set('ward', f.ward)
  set('category', f.category)
  set('department', f.department)
  set('priority', f.priority)
  set('status', f.status)
  set('overdue', f.overdue)
  set('safety', f.safety)
  set('search', f.search?.trim())
  if (f.days) set('from', new Date(appNow().getTime() - f.days * 864e5).toISOString())
  if (f.from) set('from', f.from)
  if (f.to) set('to', f.to)
  return q.toString()
}

export async function getComplaints(filters = {}, sort = { key: 'createdAt', dir: 'desc' }) {
  const qs = queryFor(filters)
  const hit = memo.get(qs)
  if (!hit || Date.now() - hit.at > TTL_MS) {
    const request = apiGet(`/api/complaints/?${qs}`).then((page) => page.results)
    memo.set(qs, { at: Date.now(), request })
    request.catch(() => memo.delete(qs))
  }
  const list = await memo.get(qs).request
  const { key, dir } = sort
  const m = dir === 'asc' ? 1 : -1
  return [...list].sort((a, b) => (a[key] > b[key] ? m : a[key] < b[key] ? -m : 0))
}

export async function getComplaint(id) {
  try {
    return await apiGet(`/api/complaints/${encodeURIComponent(String(id).trim())}/`)
  } catch (err) {
    if (err.status === 404) return null
    throw err
  }
}

export async function getRelated(complaint) {
  if (!complaint) return { group: [], recurrence: [] }
  return apiGet(`/api/complaints/${complaint.id}/related/`)
}

// The server knows who is signed in, so the name argument is not needed.
export const getCitizenComplaints = () => apiGet('/api/complaints/mine/')

export async function addComplaint({ category, description, lat, lng, address, photo }) {
  const form = new FormData()
  form.append('category', category)
  form.append('description', description)
  form.append('lat', String(lat))
  form.append('lng', String(lng))
  if (address) form.append('address', address)
  if (photo?.startsWith?.('data:')) form.append('photo', await (await fetch(photo)).blob(), 'photo.jpg')
  try {
    const created = await apiFetch('/api/complaints/', { method: 'POST', body: form })
    clearComplaintCache()
    return created
  } catch (err) { return fail(err) }
}

async function act(id, path, body) {
  try {
    const updated = await apiPost(`/api/complaints/${encodeURIComponent(id)}/${path}/`, body)
    clearComplaintCache()
    return updated
  } catch (err) { return fail(err) }
}

export const changeStatus = (id, status, _by, note) => act(id, 'status', { status, note })
export const assignComplaint = (id, staffName) => act(id, 'assign', { staff: staffName })
export const escalateComplaint = (id, _by, reason) => act(id, 'escalate', { reason })

// ---- production phase P6: the server pages, sorts and groups, so screens never load every complaint
const SORT_FIELD = { priorityScore: 'priority_score', createdAt: 'created_at', dueAt: 'due_at', id: 'code', ward: 'ward', status: 'status', category: 'category' }

export async function getComplaintPage(filters = {}, sort = { key: 'createdAt', dir: 'desc' }, page = 1, pageSize = 25) {
  const q = new URLSearchParams(queryFor(filters))
  q.set('page', String(page))
  q.set('page_size', String(pageSize))
  const field = SORT_FIELD[sort.key]
  if (field) q.set('ordering', `${sort.dir === 'desc' ? '-' : ''}${field}`)
  const res = await apiGet(`/api/complaints/?${q}`)
  return { count: res.count, rows: res.results }
}

// { mode: 'points' | 'clusters', count, fields, items } for what the map shows (zoom and bbox [s, w, n, e])
export async function getMapClusters(filters = {}, { zoom, bbox } = {}) {
  const q = new URLSearchParams(queryFor(filters))
  q.delete('page_size')
  if (zoom) q.set('zoom', String(zoom))
  if (bbox) q.set('bbox', bbox.map((v) => v.toFixed(5)).join(','))
  return apiGet(`/api/complaints/clusters/?${q}`)
}

export async function downloadComplaintsCsv(filters = {}) {
  const q = new URLSearchParams(queryFor(filters))
  q.delete('page_size')
  try {
    return await apiDownload(`/api/complaints/export/?${q}`, `civicpulse-complaints-${new Date().toISOString().slice(0, 10)}.csv`)
  } catch (err) {
    return fail(new Error(`Could not export the complaints: ${err.message}`))
  }
}

export async function getComplaintIndex() {
  const list = await getComplaints({})
  return Object.fromEntries(list.map((c) => [c.id, c]))
}
