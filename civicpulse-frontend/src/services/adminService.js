import { apiDownload, apiGet, apiPatch, apiPost, demoNow, isLive, load, readChanges, writeChanges } from './api'

export async function getUsers() {
  if (isLive) return apiGet('/api/users/')
  const base = await load('users.json')
  const { users } = readChanges()
  return users ?? base
}
const USER_FIELDS = ['name', 'email', 'phone', 'role', 'department', 'wards', 'active']

// Live mode: compares the edited list with the server's and sends only what changed
// (POST for new accounts, PATCH for edited ones). New accounts get the demo password.
export async function saveUsers(users) {
  if (!isLive) { const ch = readChanges(); ch.users = users; writeChanges(ch); return }
  const current = Object.fromEntries((await apiGet('/api/users/')).map((u) => [u.id, u]))
  const issued = [] // production: account setup links for new staff, shown once to the admin
  try {
    for (const u of users) {
      const body = Object.fromEntries(USER_FIELDS.filter((k) => u[k] !== undefined).map((k) => [k, u[k]]))
      const old = current[u.id]
      if (!old) {
        const created = await apiPost('/api/users/', body)
        if (created.setupLink) issued.push({ name: created.name, email: created.email, link: created.setupLink })
      } else {
        const changed = Object.fromEntries(Object.entries(body).filter(([k, v]) => JSON.stringify(v) !== JSON.stringify(old[k])))
        if (Object.keys(changed).length) {
          const res = await apiPatch(`/api/users/${u.id}/`, changed)
          // auth plan A4: making someone an administrator waits for a second administrator
          if (res?.pendingApproval) window.dispatchEvent(new CustomEvent('civicpulse:pending-approval', { detail: res.detail }))
        }
      }
    }
  } catch (err) {
    window.dispatchEvent(new CustomEvent('civicpulse:error', { detail: err.message }))
    throw err
  }
  return issued
}

export async function getAuditLog() {
  if (isLive) return (await apiGet('/api/audit/?page_size=10000')).results
  const base = await load('audit.json')
  return [...readChanges().audit, ...base]
}

// Records an action taken during the demo in the audit log.
// In live mode the server writes the audit log itself for every real change, so nothing is stored here.
export function logAudit({ actor, role, action, entity = 'System', entityId = '-', details }) {
  if (isLive) return
  const ch = readChanges()
  ch.audit.unshift({ id: `AU-N${ch.audit.length + 1}`, at: demoNow().toISOString(), actor, role, action, entity, entityId, details, ip: '10.12.1.5' })
  writeChanges(ch)
}

export async function getImports() {
  if (isLive) return apiGet('/api/imports/')
  return load('imports.json')
}

// Live mode only: the server validates the CSV with the same rules as this page, then turns the valid rows into complaints.
export async function importCsv(fileName, text) {
  const { batch, report } = await apiPost('/api/imports/', { file_name: fileName, csv: text })
  if (report.missingCols.length || !batch.valid) return { batch, report, created: [] }
  const res = await apiPost(`/api/imports/${batch.id}/commit/`)
  return { batch: res.batch, report, created: res.created }
}

// Live admin actions on one staff account
export const sendSetupLink = (staffId) => apiPost(`/api/users/${staffId}/setup-link/`)
export async function resetStaffMfa(staffId) {
  const res = await apiPost(`/api/users/${staffId}/reset-mfa/`)
  if (res?.pendingApproval) window.dispatchEvent(new CustomEvent('civicpulse:pending-approval', { detail: res.detail }))
  return res
}
export const reassignJobs = (staffId, to) => apiPost(`/api/users/${staffId}/reassign-jobs/`, { to })

// Auth plan A5/A6: sign a staff member out everywhere; the monthly access review for department heads
export const signOutStaff = (staffId) => apiPost(`/api/users/${staffId}/sign-out/`)
export const downloadAccessReview = () => apiDownload('/api/users/access-review/', 'civicpulse-access-review.xlsx')
