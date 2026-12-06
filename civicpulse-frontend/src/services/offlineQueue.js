// Offline queue for field work (production phase P5).
// When there is no network, a status change or a repair-evidence upload (with its photos) is kept in this
// phone's IndexedDB and sent automatically when the network returns. Items belong to the signed-in user.
import { ApiError, apiFetch } from './api'
import { clearComplaintCache } from './liveComplaints'

const DB_NAME = 'civicpulse-offline'
const STORE = 'queue'
let currentUser = null
const listeners = new Set()

function openDb() {
  return new Promise((resolve, reject) => {
    const req = window.indexedDB.open(DB_NAME, 1)
    req.onupgradeneeded = () => req.result.createObjectStore(STORE, { keyPath: 'id', autoIncrement: true })
    req.onsuccess = () => resolve(req.result)
    req.onerror = () => reject(req.error)
  })
}

async function run(mode, fn) {
  const db = await openDb()
  return new Promise((resolve, reject) => {
    const t = db.transaction(STORE, mode)
    const req = fn(t.objectStore(STORE))
    t.oncomplete = () => { db.close(); resolve(req?.result) }
    t.onerror = () => { db.close(); reject(t.error) }
  })
}

const supported = () => typeof window !== 'undefined' && 'indexedDB' in window
const isNetworkError = (err) => (err instanceof ApiError ? err.status === 0 : err instanceof TypeError)

export async function listQueue() {
  if (!supported() || !currentUser) return []
  return ((await run('readonly', (s) => s.getAll())) ?? []).filter((i) => i.user === currentUser)
}

async function changed() {
  const items = await listQueue()
  listeners.forEach((fn) => fn(items))
}

export function onQueueChange(fn) {
  listeners.add(fn)
  return () => listeners.delete(fn)
}

export function setQueueUser(id) {
  currentUser = id || null
  changed()
  if (currentUser && navigator.onLine) flushQueue()
}

async function send(item) {
  if (item.kind === 'status') {
    return apiFetch(`/api/complaints/${encodeURIComponent(item.complaintId)}/status/`, { method: 'POST', body: item.body })
  }
  const form = new FormData()
  Object.entries(item.fields).forEach(([k, v]) => form.append(k, v))
  Object.entries(item.files).forEach(([k, blob]) => form.append(k, blob, `${k}.jpg`))
  return apiFetch('/api/evidence/', { method: 'POST', body: form })
}

// Send now if possible; if the network is down, keep it on the phone. Returns { queued, result }.
// A refusal from the server (e.g. not your job) is thrown as usual: queuing would not fix it.
export async function sendOrQueue(kind, complaintId, data) {
  if (navigator.onLine !== false) {
    try {
      const result = await send({ kind, complaintId, ...data })
      clearComplaintCache()
      return { queued: false, result }
    } catch (err) {
      if (!isNetworkError(err)) throw err
    }
  }
  if (!supported()) throw new ApiError('No network, and this browser cannot keep work offline. Try again with signal.', 0)
  await run('readwrite', (s) => s.add({ kind, complaintId, ...data, user: currentUser, savedAt: new Date().toISOString(), attempts: 0, error: null }))
  await changed()
  return { queued: true }
}

let flushing = null
export function flushQueue() {
  flushing ??= (async () => {
    let sent = 0
    for (const item of await listQueue()) {
      if (item.error) continue // refused by the server: the user decides to retry or discard
      try {
        await send(item)
        await run('readwrite', (s) => s.delete(item.id))
        sent += 1
      } catch (err) {
        if (isNetworkError(err)) break // still offline: try again later, in order
        if (err.status === 401) break // session ended: keep the work; it is sent after the next sign-in (A2)
        await run('readwrite', (s) => s.put({ ...item, attempts: item.attempts + 1, error: err.message }))
      }
    }
    if (sent) {
      clearComplaintCache()
      window.dispatchEvent(new CustomEvent('civicpulse:synced', { detail: sent }))
    }
    await changed()
    return sent
  })().finally(() => { flushing = null })
  return flushing
}

export async function retryQueued(id) {
  const item = await run('readonly', (s) => s.get(id))
  if (item) await run('readwrite', (s) => s.put({ ...item, error: null }))
  return flushQueue()
}

export async function discardQueued(id) {
  await run('readwrite', (s) => s.delete(id))
  await changed()
}

if (typeof window !== 'undefined' && supported()) {
  window.addEventListener('online', () => flushQueue())
  setInterval(() => { if (navigator.onLine && currentUser) flushQueue() }, 60000)
}
