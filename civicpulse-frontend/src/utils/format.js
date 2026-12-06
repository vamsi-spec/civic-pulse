import { appNow } from '../services/api'
import { getLang, t } from '../i18n'

const IN = 'en-IN'
const loc = () => (getLang() === 'te' ? 'te-IN' : IN) // dates in Telugu when the interface is in Telugu
// "Ward 33" when the ward has no locality name, "Ward 33 · Gajuwaka" when it has one
export const wardLabel = (n, name) => (!name || name === `Ward ${n}` ? t('Ward {n}', { n }) : `${t('Ward {n}', { n })} · ${name}`)
export const fmtNum = (n) => (n ?? 0).toLocaleString(IN)
export const fmtDate = (s) => (s ? new Date(s).toLocaleDateString(loc(), { day: '2-digit', month: 'short', year: 'numeric' }) : '—')
export const fmtDateTime = (s) => (s ? new Date(s).toLocaleString(loc(), { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' }) : '—')
export const fmtHours = (h) => (h == null ? '—' : h < 48 ? t('{n} h', { n: Math.round(h) }) : t('{n} d', { n: Math.round(h / 24) }))

export function timeAgo(s) {
  if (!s) return '—'
  const diff = (appNow().getTime() - new Date(s).getTime()) / 1000
  if (diff < 60) return t('just now')
  if (diff < 3600) return t('{n} min ago', { n: Math.round(diff / 60) })
  if (diff < 86400) return t('{n} h ago', { n: Math.round(diff / 3600) })
  if (diff < 86400 * 30) return t('{n} d ago', { n: Math.round(diff / 86400) })
  return fmtDate(s)
}

export const statusTone = (s) => ({ Open: 'open', Assigned: 'open', 'In Progress': 'progress', 'On Hold': 'medium', Reopened: 'overdue', Resolved: 'resolved', Closed: 'resolved', Merged: 'neutral' }[s] ?? 'neutral')
// Status, category and department names shown to people (stored values stay in English)
export const statusLabel = (s) => t(s === 'Closed' ? 'Resolved & verified' : s)
export const nameLabel = (s) => t(s)
export const priorityTone = (p) => ({ High: 'high', Medium: 'medium', Low: 'low' }[p] ?? 'neutral')
