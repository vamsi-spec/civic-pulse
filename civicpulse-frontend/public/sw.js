/* CivicPulse service worker (production phase P5).
 *
 * Pages:   network first, fall back to the cached app shell, so the app opens with no signal.
 * Assets:  /assets/* files have content hashes in their names: cache first.
 * API:     GET requests are network first and kept for offline use (job lists, categories, wards, my profile).
 *          Writes (POST/PUT/…) are never cached: the app's offline queue keeps them until the network returns.
 * Photos:  cache first, at most 300 kept.
 * On sign-out the app asks this worker to forget all cached API answers.
 */
const VERSION = 'civicpulse-v2' // v2: auth plan A2 (cookie sessions); old caches are removed
const SHELL = `${VERSION}-shell`
const ASSETS = `${VERSION}-assets`
const API = `${VERSION}-api`
const PHOTOS = `${VERSION}-photos`
const MAX_PHOTOS = 300

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(SHELL).then((c) => c.addAll(['/', '/manifest.webmanifest', '/favicon.svg', '/icons/icon-192.png'])))
  self.skipWaiting()
})

self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    for (const key of await caches.keys()) if (!key.startsWith(VERSION)) await caches.delete(key)
    await self.clients.claim()
  })())
})

self.addEventListener('message', (event) => {
  if (event.data?.type === 'clear-api-cache') event.waitUntil(caches.delete(API))
  // Files the page loaded before this worker took control (first visit): keep them for offline use.
  if (event.data?.type === 'cache-assets') {
    const urls = (event.data.urls ?? []).filter((u) => new URL(u).origin === self.location.origin)
    event.waitUntil(caches.open(ASSETS).then((c) => Promise.all(urls.map((u) => c.add(u).catch(() => {})))))
  }
})

const isApi = (url) => url.pathname.startsWith('/api/')
// Account answers are not kept, except who is signed in (so a field worker can reopen the app offline).
const cacheableApi = (url) => isApi(url) && (!url.pathname.startsWith('/api/auth/') || ['/api/auth/me/', '/api/auth/session/'].includes(url.pathname))
const isPhoto = (url) => url.pathname.startsWith('/media/') || url.pathname.startsWith('/images/')

async function networkFirst(request, cacheName, fallbackUrl) {
  const cache = await caches.open(cacheName)
  try {
    const response = await fetch(request)
    if (response.ok) cache.put(request, response.clone())
    return response
  } catch {
    const hit = await cache.match(request, { ignoreVary: true }) ?? (fallbackUrl && await caches.match(fallbackUrl))
    return hit ?? Response.error()
  }
}

async function cacheFirst(request, cacheName, limit) {
  const cache = await caches.open(cacheName)
  const hit = await cache.match(request, { ignoreVary: true })
  if (hit) return hit
  const response = await fetch(request)
  if (response.ok || response.type === 'opaque') {
    await cache.put(request, response.clone())
    if (limit) {
      const keys = await cache.keys()
      for (const old of keys.slice(0, Math.max(0, keys.length - limit))) await cache.delete(old)
    }
  }
  return response
}

self.addEventListener('fetch', (event) => {
  const { request } = event
  if (request.method !== 'GET') return // writes go straight to the network (the app queues them when offline)
  const url = new URL(request.url)
  if (request.mode === 'navigate') {
    event.respondWith(networkFirst(request, SHELL, '/'))
  } else if (cacheableApi(url)) {
    event.respondWith(networkFirst(request, API))
  } else if (url.origin === self.location.origin && url.pathname.startsWith('/assets/')) {
    event.respondWith(cacheFirst(request, ASSETS))
  } else if (isPhoto(url)) {
    event.respondWith(cacheFirst(request, PHOTOS, MAX_PHOTOS))
  }
})
