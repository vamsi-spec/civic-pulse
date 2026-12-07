// Data access core.
// DEMO MODE (default): reads JSON files from /public/data with a small delay, like a server would.
// LIVE MODE (npm run dev:live): files listed in LIVE_FILES come from the Django REST API instead,
// with the signed-in user's session cookie. More files move to the API phase by phase; the rest stay demo JSON.

import { solveChallenge } from './altcha'

// APP MODE: production builds (npm run build:prod, or VITE_APP_MODE=production) always use the API and hide every demo tool.
export const APP_MODE = import.meta.env.VITE_APP_MODE === 'production' || import.meta.env.MODE === 'prod' ? 'production' : 'demo'
export const isProduction = APP_MODE === 'production'
export const DATA_MODE = isProduction || import.meta.env.VITE_DATA_MODE === 'live' || import.meta.env.MODE === 'live' ? 'live' : 'demo'
export const isLive = DATA_MODE === 'live'
export const API_URL = (import.meta.env.VITE_API_URL || 'http://localhost:8000').replace(/\/$/, '')

// demo file → API endpoint (phase B2: reference data)
const LIVE_FILES = {
  'categories.json': '/api/categories/',
  'departments.json': '/api/departments/',
  'wards.geojson': '/api/wards/geojson/',
  'weather.json': '/api/weather/',
  'config.json': '/api/config/',
  'meta.json': '/api/meta/',
}

const cache = new Map()
const DELAY_MS = 250

export const sleep = (ms = DELAY_MS) => new Promise((r) => setTimeout(r, ms))

export async function load(name) {
  const endpoint = isLive && LIVE_FILES[name]
  if (!cache.has(name)) {
    const request = endpoint
      ? apiGet(endpoint)
      : fetch(`/data/${name}`).then((r) => {
        if (!r.ok) throw new Error(`Could not load ${name} (${r.status}). Run "npm run generate-data".`)
        return r.json()
      })
    // a failed request is not cached, so the next screen can try again
    cache.set(name, request.catch((err) => { cache.delete(name); throw err }))
  }
  const data = await cache.get(name)
  if (!endpoint) await sleep()
  return data
}

// Forget a cached file so the next load() fetches it again (after saving changes).
export const invalidate = (name) => cache.delete(name)

// ------------------------------------------------------------------ REST API client (live mode)
// Auth plan A2: the browser is signed in by an HttpOnly session cookie that no script can read. There are no tokens
// in this file any more. Requests that change something send the CSRF token (from the csrftoken cookie, which the
// server sets on GET /api/auth/session/) in the X-CSRFToken header.
try { localStorage.removeItem('civicpulse.tokens') } catch { /* tokens kept by versions before A2: forget them */ }

const UNSAFE = new Set(['POST', 'PUT', 'PATCH', 'DELETE'])
function csrfToken() {
  const m = document.cookie.match(/(?:^|;\s*)(?:__Host-csrftoken|csrftoken)=([^;]+)/)
  return m ? decodeURIComponent(m[1]) : ''
}

export class ApiError extends Error {
  constructor(message, status = 0, body = null) {
    super(message)
    this.status = status
    this.body = body
  }
}

// Turn a DRF error body into one readable sentence.
function errorMessage(body, status) {
  if (status === 0) return `Cannot reach the CivicPulse server at ${API_URL}. Is the backend running (docker compose up)?`
  if (status === 403) return body?.detail || 'Your role is not allowed to do this.'
  if (status === 429) return body?.detail || 'Too many attempts. Please wait a minute and try again.'
  if (body?.detail) return body.detail
  if (body && typeof body === 'object') {
    const [field, msgs] = Object.entries(body)[0] ?? []
    if (field) return `${field === 'non_field_errors' ? '' : `${field}: `}${[].concat(msgs).join(' ')}`
  }
  return `Server error (${status}). Please try again.`
}

// When the session times out (moves with activity). The SessionTimeout component warns two minutes before.
function noteExpiry(res) {
  const at = res.headers.get('X-Session-Expires')
  if (at) window.dispatchEvent(new CustomEvent('civicpulse:session-expires', { detail: at }))
}

// One place for every request. Options:
//   auth: false        a 401 is an answer (wrong password), not "your session ended"
//   background: true   checks that are not the user's activity (notification bell); they do not keep the session alive
//   raw: true          return the Response (file downloads)
// Auth plan A5: when the server asks the person to confirm who they are (code reauth_required), the dialog
// registered here (ReauthDialog) asks for it; the request is then sent again. Resolves false if they cancel.
let reauthHandler = null
export const setReauthHandler = (fn) => { reauthHandler = fn }

export async function apiFetch(path, { method = 'GET', body, auth = true, background = false, raw = false, retried = false, solvedOnce = false, reauthed = false } = {}) {
  const headers = { Accept: 'application/json' }
  const isForm = body instanceof FormData
  if (body !== undefined && !isForm) headers['Content-Type'] = 'application/json'
  if (UNSAFE.has(method)) {
    if (!csrfToken()) await fetch(`${API_URL}/api/auth/session/`, { credentials: 'include' }).catch(() => null)
    headers['X-CSRFToken'] = csrfToken()
  }
  if (background) headers['X-CivicPulse-Background'] = '1'

  let res
  try {
    res = await fetch(`${API_URL}${path}`, {
      method, headers, credentials: 'include', body: body === undefined || isForm ? body : JSON.stringify(body),
    })
  } catch {
    throw new ApiError(errorMessage(null, 0), 0)
  }
  noteExpiry(res)
  if (raw && res.ok) return res
  const data = res.status === 204 ? null : await res.json().catch(() => null)
  if (!res.ok) {
    // auth plan A3: after repeated failures the server asks this browser to do a little work first (no puzzle)
    if (res.status === 401 && data?.code === 'challenge_required' && !isForm && !solvedOnce) {
      const altcha = await solveChallenge(data.challenge)
      if (altcha) return apiFetch(path, { method, body: { ...(body ?? {}), altcha }, auth, background, raw, retried, solvedOnce: true, reauthed })
    }
    if (res.status === 403 && data?.code === 'reauth_required' && reauthHandler && !reauthed) {
      if (await reauthHandler(data)) return apiFetch(path, { method, body, auth, background, raw, retried, solvedOnce, reauthed: true })
      throw new ApiError('Cancelled: this needs you to confirm it is you.', 403, data)
    }
    // the CSRF token changed (new sign-in in another tab): fetch the current one and try once more
    if (res.status === 403 && /CSRF/.test(data?.detail ?? '') && !retried) {
      await fetch(`${API_URL}/api/auth/session/`, { credentials: 'include' }).catch(() => null)
      return apiFetch(path, { method, body, auth, background, raw, retried: true, solvedOnce, reauthed })
    }
    if (res.status === 401 && auth) {
      window.dispatchEvent(new Event('civicpulse:logout'))
      throw new ApiError('Your session has ended. Please sign in again.', 401, data)
    }
    if (res.status === 403 && ['password_change_required', 'mfa_setup_required', 'privacy_required', 'profile_required'].includes(data?.code)) {
      window.dispatchEvent(new CustomEvent('civicpulse:account-required', { detail: data.code }))
    }
    throw new ApiError(errorMessage(data, res.status), res.status, data)
  }
  return data
}

export const apiGet = (path, opts) => apiFetch(path, opts)
export const apiPost = (path, body, opts) => apiFetch(path, { ...opts, method: 'POST', body })
export const apiPut = (path, body) => apiFetch(path, { method: 'PUT', body })
export const apiPatch = (path, body) => apiFetch(path, { method: 'PATCH', body })

// Download a file from the API (CSV, reports, my data) and save it with the server's file name, or `fallbackName`.
// Returns the file name.
export async function apiDownload(path, fallbackName) {
  const res = await apiFetch(path, { raw: true })
  const name = /filename="([^"]+)"/.exec(res.headers.get('Content-Disposition') ?? '')?.[1] ?? fallbackName
  const url = URL.createObjectURL(await res.blob())
  const a = Object.assign(document.createElement('a'), { href: url, download: name })
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 5000)
  return name
}

// Who is signed in on this browser (null if no one). Also gets the CSRF cookie.
export const getSession = () => apiFetch('/api/auth/session/', { auth: false })

// ------------------------------------------------------------------ demo clock and session changes

// The app's "now". All ages, overdue checks and "last 30 days" filters are measured from appNow().
// Demo mode: the demo dataset's "today" (7 Nov 2026) plus the time since the page was opened, so the data always
// looks current. Live and production: the server's clock (synced once at start-up by syncClock); on a production
// server that is the real time, on a demo server it is the server's own demo clock.
export const REFERENCE_DATE = new Date('2026-11-07T18:00:00+05:30')
const OPENED_AT = Date.now()
let serverOffsetMs = 0
export const appNow = () => (isLive
  ? new Date(Date.now() + serverOffsetMs)
  : new Date(REFERENCE_DATE.getTime() + (Date.now() - OPENED_AT)))
export const demoNow = appNow // older name, kept for existing callers

export async function syncClock() {
  if (!isLive) return
  try {
    const t0 = Date.now()
    const res = await fetch(`${API_URL}/api/meta/`)
    const t1 = Date.now()
    const meta = await res.json()
    if (meta.serverNow) serverOffsetMs = new Date(meta.serverNow).getTime() - (t0 + t1) / 2
  } catch { /* server unreachable: use this device's clock; screens show the connection error */ }
}

// Small per-browser store for changes made during a demo (new complaints, status updates, reviews).
const KEY = 'civicpulse.demo.changes'
const EMPTY = () => ({ added: [], patches: {}, reviews: {}, evidence: [], config: null, users: null, categories: null, audit: [] })
export function readChanges() {
  try { return { ...EMPTY(), ...(JSON.parse(sessionStorage.getItem(KEY)) ?? {}) } } catch { return EMPTY() }
}
export function writeChanges(changes) {
  try { sessionStorage.setItem(KEY, JSON.stringify(changes)) } catch { /* storage unavailable: changes last until refresh */ }
}
export function resetDemo() {
  try { sessionStorage.removeItem(KEY) } catch { /* ignore */ }
}
