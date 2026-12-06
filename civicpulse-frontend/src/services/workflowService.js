// Production workflow (P3): transfer, citizen rating and reopen, notes, notifications and SLA reports.
// These need the CivicPulse server; in the offline demo they return empty results or explain why.
import { apiDownload, apiGet, apiPost, apiPut, isLive } from './api'
import { clearComplaintCache } from './liveComplaints'

const OFFLINE = 'This needs the CivicPulse server (it is not part of the offline demo).'

function fail(err) {
  window.dispatchEvent(new CustomEvent('civicpulse:error', { detail: err.message }))
  throw err
}

async function act(id, path, body) {
  if (!isLive) return fail(new Error(OFFLINE))
  try {
    const updated = await apiPost(`/api/complaints/${encodeURIComponent(id)}/${path}/`, body)
    clearComplaintCache()
    return updated
  } catch (err) { return fail(err) }
}

export const transferComplaint = (id, category, reason) => act(id, 'transfer', { category, reason })
export const rateComplaint = (id, rating, feedback) => act(id, 'feedback', { rating, feedback })
export const reopenComplaint = (id, reason) => act(id, 'reopen-request', { reason })

export async function getNotes(id) {
  if (!isLive) return []
  return (await apiGet(`/api/complaints/${encodeURIComponent(id)}/notes/`)).notes
}
export async function addNote(id, text, internal) {
  if (!isLive) return fail(new Error(OFFLINE))
  try {
    return (await apiPost(`/api/complaints/${encodeURIComponent(id)}/notes/`, { text, internal })).notes
  } catch (err) { return fail(err) }
}

// ---- notifications (the bell)
export async function getNotifications(limit = 15) {
  if (!isLive) return { unread: 0, items: [] }
  return apiGet(`/api/notifications/?limit=${limit}`, { background: true }) // checking for news is not activity (A2)
}
export const markNotificationsRead = (ids) => (isLive
  ? apiPost('/api/notifications/read/', ids ? { ids } : { all: true })
  : Promise.resolve({ marked: 0, unread: 0 }))

// ---- SMS / email preferences and the admin outbox (P4)
export const getNotificationPrefs = () => (isLive ? apiGet('/api/notifications/preferences/') : Promise.resolve({ sms: true, email: true, dailyDigest: true }))
export async function saveNotificationPrefs(patch) {
  try { return await apiPut('/api/notifications/preferences/', patch) } catch (err) { return fail(err) }
}
export async function getOutbox({ status, channel, complaint } = {}) {
  const q = new URLSearchParams()
  if (status) q.set('status', status)
  if (channel) q.set('channel', channel)
  if (complaint?.trim()) q.set('complaint', complaint.trim())
  return apiGet(`/api/notifications/outbox/?${q}`)
}
export async function retryMessage(id) {
  try { return await apiPost(`/api/notifications/outbox/${id}/retry/`) } catch (err) { return fail(err) }
}

// ---- SLA reports
function reportQuery({ month, from, to, department } = {}) {
  const q = new URLSearchParams()
  if (month) q.set('month', month)
  else {
    if (from) q.set('from', from)
    if (to) q.set('to', to)
  }
  if (department && department !== 'all') q.set('department', department)
  return q
}

export async function getSlaReport(params) {
  if (!isLive) return fail(new Error(OFFLINE))
  return apiGet(`/api/reports/sla/?${reportQuery(params)}`)
}

// Files need the raw response, so this uses fetch directly (a refresh is attempted through apiGet on 401).
export async function downloadSlaReport(params, kind) {
  if (!isLive) return fail(new Error(OFFLINE))
  const q = reportQuery(params)
  q.set('download', kind)
  try {
    return await apiDownload(`/api/reports/sla/?${q}`, `civicpulse-sla.${kind}`)
  } catch (err) {
    return fail(new Error(`Could not download the report: ${err.message}`))
  }
}
