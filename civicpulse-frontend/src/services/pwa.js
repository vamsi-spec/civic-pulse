// Installable app and offline support (production phase P5). Only production builds register the service
// worker: in `npm run dev` it would cache files that Vite changes on every save.
export function registerServiceWorker() {
  if (!import.meta.env.PROD || !('serviceWorker' in navigator)) return
  window.addEventListener('load', async () => {
    try {
      const reg = await navigator.serviceWorker.register('/sw.js')
      await navigator.serviceWorker.ready
      // Files loaded before the worker took control (first visit) are handed over for offline use.
      const urls = performance.getEntriesByType('resource').map((e) => e.name).filter((u) => u.includes('/assets/'))
      ;(reg.active ?? navigator.serviceWorker.controller)?.postMessage({ type: 'cache-assets', urls })
    } catch { /* offline support is optional: the site still works */ }
  })
}

export function clearOfflineCache() {
  navigator.serviceWorker?.controller?.postMessage({ type: 'clear-api-cache' })
}

// "Install app" button: the browser offers the prompt once; keep it until the user presses the button.
let deferred = null
const waiting = new Set()
if (typeof window !== 'undefined') {
  window.addEventListener('beforeinstallprompt', (e) => { e.preventDefault(); deferred = e; waiting.forEach((fn) => fn(true)) })
  window.addEventListener('appinstalled', () => { deferred = null; waiting.forEach((fn) => fn(false)) })
}
export const canInstall = () => Boolean(deferred)
export function onInstallChange(fn) { waiting.add(fn); return () => waiting.delete(fn) }
export async function installApp() {
  if (!deferred) return false
  deferred.prompt()
  const { outcome } = await deferred.userChoice
  deferred = null
  waiting.forEach((fn) => fn(false))
  return outcome === 'accepted'
}
