import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { ROLES } from '../config/roles'
import { apiGet, apiPatch, apiPost, getSession, isLive } from '../services/api'
import SessionTimeout from '../components/auth/SessionTimeout'
import SecondStepBanner from '../components/auth/SecondStepBanner'
import ReauthDialog from '../components/auth/ReauthDialog'
import { setQueueUser } from '../services/offlineQueue'
import { clearOfflineCache } from '../services/pwa'
import { changeLanguage, getLang, hasChosenLanguage } from '../i18n'

// DEMO MODE: no passwords, the chosen role is kept in localStorage.
// LIVE MODE: email + password (or SMS code) are checked by the Django API, which starts a session in an HttpOnly
// cookie (auth plan A2) and returns the user's profile. No token is ever visible to this code.
const AuthContext = createContext(null)
const KEY = 'civicpulse.role'
// The last signed-in profile (name, role; not a credential), so the field app still opens without signal.
const PROFILE = 'civicpulse.profile'
const saveProfile = (u) => { try { if (u) localStorage.setItem(PROFILE, JSON.stringify(u)); else localStorage.removeItem(PROFILE) } catch { /* storage unavailable */ } }
const savedProfile = () => { try { return JSON.parse(localStorage.getItem(PROFILE)) } catch { return null } }

// What the top bar and pages show for a live user. The six demo people keep their demo titles.
function toUiUser(apiUser) {
  const role = ROLES[apiUser.role]
  const persona = role?.user?.name === apiUser.name ? role.user : null
  return {
    ...apiUser,
    title: persona?.title ?? [role?.label, apiUser.department].filter(Boolean).join(', '),
    initials: persona?.initials ?? apiUser.initials,
  }
}

export function AuthProvider({ children }) {
  // demo mode state
  const [demoKey, setDemoKey] = useState(() => {
    if (isLive) return null
    try { return localStorage.getItem(KEY) } catch { return null }
  })
  // live mode state
  const [liveUser, setLiveUser] = useState(null)
  const [checking, setChecking] = useState(() => isLive)

  // Live: who is signed in on this browser (the cookie decides). Without signal, the last profile is used so the
  // field app can show saved work and queue new work; the server still checks the session when it is sent.
  useEffect(() => {
    if (!checking) return
    getSession()
      .then((r) => { setLiveUser(r?.user ? toUiUser(r.user) : null); saveProfile(r?.user ?? null) })
      .catch((err) => { if (err.status === 0 && savedProfile()) setLiveUser(toUiUser(savedProfile())) })
      .finally(() => setChecking(false))
  }, [checking])

  // Language: a choice made on this device wins (and is saved to the profile, so SMS match); otherwise use the profile's.
  useEffect(() => {
    if (!liveUser?.language) return
    if (!hasChosenLanguage()) changeLanguage(liveUser.language)
    else if (liveUser.language !== getLang()) apiPatch('/api/auth/me/', { language: getLang() }).catch(() => {})
  }, [liveUser?.id]) // eslint-disable-line react-hooks/exhaustive-deps

  // Offline work saved on this phone belongs to the signed-in person only.
  useEffect(() => { setQueueUser(liveUser ? liveUser.email || liveUser.phone || String(liveUser.id) : null) }, [liveUser])

  // Live: the API client signals an expired session, or that the account must be set up first.
  const refreshUser = useCallback(async () => {
    if (!isLive) return null
    const u = toUiUser(await apiGet('/api/auth/me/'))
    setLiveUser(u)
    return u
  }, [])
  useEffect(() => {
    const onLogout = () => { setLiveUser(null); saveProfile(null) }
    const onAccount = () => { refreshUser().catch(() => {}) }
    window.addEventListener('civicpulse:logout', onLogout)
    window.addEventListener('civicpulse:account-required', onAccount)
    return () => {
      window.removeEventListener('civicpulse:logout', onLogout)
      window.removeEventListener('civicpulse:account-required', onAccount)
    }
  }, [refreshUser])

  // Live: any sign-in answer (password, two-step code, SMS code, password change); the cookie is already set
  const signedIn = useCallback((res) => {
    setLiveUser(toUiUser(res.user))
    saveProfile(res.user)
    return res
  }, [])

  // Demo: login('officer'). Live: await login({ email, password }) – throws an ApiError with a readable message.
  // With two-step sign-in on, it returns { mfaRequired, mfaTicket } and verifyMfa(ticket, code) finishes it.
  const login = useCallback(async (arg) => {
    if (!isLive) {
      setDemoKey(arg)
      try { localStorage.setItem(KEY, arg) } catch { /* storage unavailable */ }
      return {}
    }
    const res = await apiPost('/api/auth/login/', arg, { auth: false })
    if (res.mfaRequired) return res
    return signedIn(res)
  }, [signedIn])
  const verifyMfa = useCallback(async (mfaTicket, code) => signedIn(
    await apiPost('/api/auth/login/mfa/', { mfaTicket, code }, { auth: false })), [signedIn])
  // Auth plan A4: the second step with a passkey, or with a recovery code (lost phone)
  const verifyPasskey = useCallback(async (mfaTicket) => {
    const { signWithPasskey } = await import('../services/webauthn')
    const options = await apiPost('/api/auth/login/passkey/options/', { mfaTicket }, { auth: false })
    const credential = await signWithPasskey(options)
    return signedIn(await apiPost('/api/auth/login/passkey/', { mfaTicket, credential }, { auth: false }))
  }, [signedIn])
  const verifyRecovery = useCallback(async (mfaTicket, recoveryCode) => signedIn(
    await apiPost('/api/auth/login/mfa/', { mfaTicket, recoveryCode }, { auth: false })), [signedIn])
  // Citizens: mobile number + SMS code
  // extra: the captcha answer ({ captchaId, captcha })
  const requestOtp = useCallback((phone, language, extra = {}) => apiPost('/api/auth/otp/', { phone, language, ...extra }, { auth: false }), [])
  // acceptPrivacy: the privacy notice version the citizen agreed to on the sign-in form (DPDP Act, phase P7)
  // extra: { mode: 'register' | 'login', profile } (government-style registration)
  const verifyOtp = useCallback(async (phone, code, acceptPrivacy, extra = {}) => signedIn(
    await apiPost('/api/auth/otp/verify/', { phone, code, acceptPrivacy, ...extra }, { auth: false })), [signedIn])
  // Staff: the 6-digit code sent to the registered mobile
  const verifySms = useCallback(async (mfaTicket, smsCode) => signedIn(
    await apiPost('/api/auth/login/mfa/', { mfaTicket, smsCode }, { auth: false })), [signedIn])

  const logout = useCallback(() => {
    if (isLive) {
      apiPost('/api/auth/logout/', {}, { auth: false }).catch(() => {}) // ends the session on the server
      saveProfile(null); setLiveUser(null); clearOfflineCache(); return
    }
    setDemoKey(null)
    try { localStorage.removeItem(KEY) } catch { /* storage unavailable */ }
  }, [])

  const value = useMemo(() => {
    const roleKey = isLive ? liveUser?.role ?? null : demoKey
    const role = roleKey ? ROLES[roleKey] : null
    const user = isLive ? liveUser : role?.user
    return { role, roleKey, user, login, logout, isLive, verifyMfa, verifyPasskey, verifyRecovery, verifySms, requestOtp, verifyOtp, signedIn, refreshUser }
  }, [demoKey, liveUser, login, logout, verifyMfa, verifyPasskey, verifyRecovery, verifySms, requestOtp, verifyOtp, signedIn, refreshUser])

  if (checking) {
    return <div className="grid min-h-screen place-items-center text-sm text-muted">Signing you in…</div>
  }
  return (
    <AuthContext.Provider value={value}>
      {children}
      {isLive && liveUser && <SessionTimeout onExpired={logout} />}
      {isLive && liveUser && <ReauthDialog />}
      {isLive && liveUser?.mfaDueBy && !liveUser.mfaSetupRequired && <SecondStepBanner dueBy={liveUser.mfaDueBy} />}
    </AuthContext.Provider>
  )
}

export const useAuth = () => useContext(AuthContext)
