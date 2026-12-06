import { isLive, load, readChanges, writeChanges, appNow, demoNow } from './api'
import * as live from './liveComplaints'

// Each exported function has a demo version (below) and a live version (liveComplaints.js, Django API).

const OPEN = ['Open', 'Assigned', 'In Progress', 'On Hold', 'Reopened']

async function allComplaints() {
  const base = await load('complaints.json')
  const { added, patches } = readChanges()
  const merged = base.map((c) => (patches[c.id] ? { ...c, ...patches[c.id] } : c))
  return [...added, ...merged]
}

/**
 * filters: { ward, category, department, status ('open'|'closed'|exact), priority, search, from, to, days, safety }
 * sort: { key, dir }
 */
export async function getComplaints(filters = {}, sort = { key: 'createdAt', dir: 'desc' }) {
  if (isLive) return live.getComplaints(filters, sort)
  let list = await allComplaints()
  const f = filters
  const since = f.days ? appNow().getTime() - f.days * 864e5 : null
  list = list.filter((c) =>
    (!f.ward || f.ward === 'all' || c.ward === Number(f.ward)) &&
    (!f.category || f.category === 'all' || c.category === f.category) &&
    (!f.department || f.department === 'all' || c.department === f.department) &&
    (!f.priority || f.priority === 'all' || c.priority === f.priority) &&
    (!f.status || f.status === 'all' || (f.status === 'open' ? OPEN.includes(c.status) : f.status === 'closed' ? !OPEN.includes(c.status) : c.status === f.status)) &&
    (f.overdue == null || c.overdue === f.overdue) &&
    (f.safety == null || c.safety === f.safety) &&
    (!since || new Date(c.createdAt).getTime() >= since) &&
    (!f.search || `${c.id} ${c.description} ${c.wardName} ${c.citizen} ${c.address}`.toLowerCase().includes(f.search.toLowerCase())),
  )
  const { key, dir } = sort
  const m = dir === 'asc' ? 1 : -1
  return [...list].sort((a, b) => (a[key] > b[key] ? m : a[key] < b[key] ? -m : 0))
}

// One page of the list (P6). Live: the server pages and sorts. Demo: the same answer from the demo files.
export async function getComplaintPage(filters = {}, sort = { key: 'createdAt', dir: 'desc' }, page = 1, pageSize = 25) {
  if (isLive) return live.getComplaintPage(filters, sort, page, pageSize)
  const all = await getComplaints(filters, sort)
  return { count: all.length, rows: all.slice((page - 1) * pageSize, page * pageSize) }
}

// Map markers for the current view (P6). Demo returns null: the demo map draws its (small) list directly.
export const getMapClusters = (filters, view) => (isLive ? live.getMapClusters(filters, view) : Promise.resolve(null))
export const downloadComplaintsCsv = (filters) => (isLive ? live.downloadComplaintsCsv(filters) : Promise.resolve(false))

export async function getComplaint(id) {
  if (isLive) return live.getComplaint(id)
  const list = await allComplaints()
  return list.find((c) => c.id.toLowerCase() === String(id).trim().toLowerCase()) ?? null
}

export async function getRelated(complaint) {
  if (isLive) return live.getRelated(complaint)
  if (!complaint) return { group: [], recurrence: [] }
  const list = await allComplaints()
  const group = complaint.groupId ? list.filter((c) => c.groupId === complaint.groupId && c.id !== complaint.id) : []
  const recurrence = list.filter((c) => c.recurrenceOf === complaint.id || complaint.recurrenceOf === c.id)
  return { group, recurrence }
}

export async function getCitizenComplaints(name) {
  if (isLive) return live.getCitizenComplaints()
  const list = await allComplaints()
  return list.filter((c) => c.citizen === name)
}

// ---- mutations: demo versions are kept in sessionStorage ----
export async function addComplaint(input) {
  if (isLive) return live.addComplaint(input)
  const { category, department, description, lat, lng, ward, wardName, address, citizen, photo, slaHours, severity = 0.5, safety = false } = input
  const ch = readChanges()
  const now = demoNow()
  const id = `CP-AP-${String(9000 + ch.added.length + 1).padStart(5, '0')}`
  const c = {
    id, category, department, description, lat, lng, ward, wardName, address, citizen,
    phone: '+91 98765 43210', source: 'Web Portal', createdAt: now.toISOString(),
    dueAt: new Date(now.getTime() + slaHours * 36e5).toISOString(), photo: photo ?? `/images/categories/${category}.svg`,
    assignedTo: null, officer: null, closedAt: null, resolvedAt: null, status: 'Open',
    history: [{ status: 'Submitted', at: now.toISOString(), by: citizen, note: 'Received via Web Portal' }],
    resolutionHours: null, overdue: false, isOpen: true, groupId: null, reportCount: 1,
    priorityComponents: { severity, overdue: 0, recurrence: 0, population: 0.5, reports: 0 },
    priorityScore: Math.round((0.3 * severity + 0.15 * 0.5) * 1000) / 10, priority: safety ? 'High' : severity >= 0.6 ? 'Medium' : 'Low', safety, recurrenceOf: null, duplicateOf: null, hotspotId: null,
    isSynthetic: true, isNew: true,
  }
  ch.added.unshift(c)
  writeChanges(ch)
  return c
}

export async function updateComplaint(id, patch, historyEntry) {
  const ch = readChanges()
  const added = ch.added.find((c) => c.id === id)
  if (added) {
    Object.assign(added, patch)
    if (historyEntry) added.history = [...added.history, historyEntry]
  } else {
    const base = (await load('complaints.json')).find((c) => c.id === id)
    const prev = ch.patches[id] ?? {}
    const history = historyEntry ? [...(prev.history ?? base.history), historyEntry] : prev.history
    ch.patches[id] = { ...prev, ...patch, ...(history ? { history } : {}) }
  }
  if (historyEntry) {
    ch.audit.unshift({ id: `AU-N${ch.audit.length + 1}`, at: historyEntry.at, actor: historyEntry.by, role: 'demo user', action: historyEntry.status === 'Assigned' ? 'Complaint assigned' : historyEntry.status === 'Escalated' ? 'Complaint escalated' : 'Status changed', entity: 'Complaint', entityId: id, details: historyEntry.note, ip: '10.12.1.5' })
  }
  writeChanges(ch)
  return getComplaint(id)
}

export const changeStatus = (id, status, by, note) => (isLive
  ? live.changeStatus(id, status, by, note)
  : updateComplaint(id, { status, isOpen: OPEN.includes(status) }, { status, at: demoNow().toISOString(), by, note }))

export async function assignComplaint(id, staffName, by) {
  if (isLive) return live.assignComplaint(id, staffName, by)
  return updateComplaint(id, { assignedTo: staffName, status: 'Assigned', isOpen: true }, { status: 'Assigned', at: demoNow().toISOString(), by, note: `Assigned to ${staffName}` })
}

export async function escalateComplaint(id, by, reason) {
  if (isLive) return live.escalateComplaint(id, by, reason)
  return updateComplaint(id, { priority: 'High', escalated: true }, { status: 'Escalated', at: demoNow().toISOString(), by, note: reason || 'Escalated to department head' })
}

// Look up many complaints at once: returns { [id]: complaint }
export async function getComplaintIndex() {
  if (isLive) return live.getComplaintIndex()
  const list = await allComplaints()
  return Object.fromEntries(list.map((c) => [c.id, c]))
}
