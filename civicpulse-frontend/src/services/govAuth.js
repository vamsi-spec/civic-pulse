// Government-style sign-in: captcha, citizen registration details, email confirmation, DigiLocker (Aadhaar).
import { apiFetch, apiGet, apiPost, isLive } from './api'

export const getCaptcha = () => apiGet('/api/auth/captcha/', { auth: false })
export const getPublicWards = async () => (isLive ? (await apiGet('/api/wards/', { auth: false })).map((w) => ({ number: w.number, name: w.name })) : [])

export const getMyProfile = () => apiGet('/api/auth/profile/')
export const saveMyProfile = (details) => apiFetch('/api/auth/profile/', { method: 'PUT', body: details })
export const sendEmailCode = (email) => apiPost('/api/auth/profile/email/', { email })
export const verifyEmailCode = (code) => apiPost('/api/auth/profile/email/verify/', { code })

export const aadhaarStatus = () => apiGet('/api/auth/aadhaar/')
export async function startAadhaar() {
  const { redirectUrl } = await apiPost('/api/auth/aadhaar/start/')
  window.location.assign(redirectUrl) // DigiLocker brings the browser back to the account page
}
