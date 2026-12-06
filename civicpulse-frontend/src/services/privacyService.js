// Personal data rights (DPDP Act 2023, production phase P7): notice facts, consent, download, erase, requests.
import { apiDownload, apiGet, apiPost, isLive } from './api'

const DEFAULTS = {
  version: '2026-12-05',
  grievanceOfficer: { name: 'To be appointed by GVMC', designation: 'Grievance Officer (personal data)', email: 'privacy@civicpulse.local', phone: '', address: 'Greater Visakhapatnam Municipal Corporation, Tenneti Bhavan, Visakhapatnam' },
  retention: { personalDetailsDaysAfterClosure: 730, messageLogDays: 180, notificationDays: 365 },
  responseDays: 90,
}

function fail(err) {
  window.dispatchEvent(new CustomEvent('civicpulse:error', { detail: err.message }))
  throw err
}

export const getPrivacyInfo = () => (isLive ? apiGet('/api/public/privacy/').catch(() => DEFAULTS) : Promise.resolve(DEFAULTS))
export const acceptPrivacy = (version) => apiPost('/api/auth/privacy/', { version })

export async function downloadMyData() {
  try {
    return await apiDownload('/api/privacy/my-data/', `civicpulse-my-data-${new Date().toISOString().slice(0, 10)}.json`)
  } catch (err) {
    return fail(new Error(`Could not download your data: ${err.message}`))
  }
}

export async function deleteMyAccount() {
  try { return await apiPost('/api/privacy/delete-account/', { confirm: 'DELETE' }) } catch (err) { return fail(err) }
}
export const getPrivacyRequests = () => (isLive ? apiGet('/api/privacy/requests/').then((r) => r.requests) : Promise.resolve([]))
export async function makePrivacyRequest(kind, details) {
  try { return await apiPost('/api/privacy/requests/', { kind, details }) } catch (err) { return fail(err) }
}
export async function resolvePrivacyRequest(id, status, response) {
  try { return await apiPost(`/api/privacy/requests/${id}/resolve/`, { status, response }) } catch (err) { return fail(err) }
}
