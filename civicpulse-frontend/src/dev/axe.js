// Automated accessibility check in development (production phase P5).
// Open the development site with ?axe=1 (e.g. http://localhost:5173/?axe=1). On every page you open, axe-core checks the page against
// WCAG 2.1 A/AA and prints the problems in the browser console; a small badge shows the count.
// Never part of a production build.
let timer = null
let badge = null

function show(count, serious) {
  badge ??= Object.assign(document.createElement('button'), { type: 'button', title: 'axe accessibility check: open the console for details' })
  badge.style.cssText = 'position:fixed;left:12px;bottom:12px;z-index:2000;padding:6px 10px;border-radius:6px;font:600 12px system-ui;color:#fff;border:0;cursor:pointer;'
  badge.style.background = serious ? '#B91C1C' : count ? '#B45309' : '#047857'
  badge.textContent = count ? `axe: ${count} issue${count > 1 ? 's' : ''} (${serious} serious)` : 'axe: no issues'
  badge.onclick = () => console.info('[axe] see the grouped messages above')
  if (!badge.isConnected) document.body.appendChild(badge)
}

async function run() {
  const { default: axe } = await import('axe-core')
  const result = await axe.run(document, {
    runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'] },
    exclude: [['.leaflet-container']], // map tiles are images from the tile server; the map has its own label
  })
  const serious = result.violations.filter((v) => ['serious', 'critical'].includes(v.impact))
  console.groupCollapsed(`[axe] ${location.pathname}: ${result.violations.length} rule(s) failed, ${serious.length} serious`)
  for (const v of result.violations) {
    console.groupCollapsed(`${v.impact}: ${v.help} (${v.nodes.length})  ${v.helpUrl}`)
    v.nodes.forEach((n) => console.log(n.target.join(' '), n.failureSummary))
    console.groupEnd()
  }
  console.groupEnd()
  show(result.violations.length, serious.length)
}

export function startAxe() {
  const schedule = () => { clearTimeout(timer); timer = setTimeout(() => run().catch((e) => console.warn('[axe]', e)), 1500) }
  // re-check when the page changes (but not when only our own badge changed)
  new window.MutationObserver((list) => { if (!list.every((m) => badge?.contains(m.target))) schedule() })
    .observe(document.body, { childList: true, subtree: true })
  window.addEventListener('popstate', schedule)
  schedule()
}
