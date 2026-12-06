// Auth plan A4: second steps (passkeys, recovery codes) and the four-eyes approvals for administrators.
import { apiFetch, apiGet, apiPost } from './api'
import { createPasskey } from './webauthn'

export const listPasskeys = () => apiGet('/api/auth/passkeys/')
export async function addPasskey(name) {
  const options = await apiPost('/api/auth/passkeys/options/')
  const credential = await createPasskey(options)
  return apiPost('/api/auth/passkeys/', { credential, name })
}
export const removePasskey = (id) => apiFetch(`/api/auth/passkeys/${id}/`, { method: 'DELETE' })
export const recoveryCodesLeft = () => apiGet('/api/auth/recovery-codes/')
export const newRecoveryCodes = () => apiPost('/api/auth/recovery-codes/')

export const getApprovals = () => apiGet('/api/users/approvals/')
export const decideApproval = (id, approve) => apiPost(`/api/users/approvals/${id}/`, { approve })
