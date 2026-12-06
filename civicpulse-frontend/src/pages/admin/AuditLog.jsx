import { useMemo, useState } from 'react'
import { ChevronLeft, ChevronRight, Download, ScrollText, Search } from 'lucide-react'
import PageHeader from '../../components/ui/PageHeader'
import Badge from '../../components/ui/Badge'
import Skeleton from '../../components/ui/Skeleton'
import { useData } from '../../hooks'
import { getAuditLog } from '../../services'
import { fmtDateTime } from '../../utils/format'
import { downloadCsv } from '../../utils/csv'

const PAGE = 20
const TONE = { 'Status changed': 'progress', 'Complaint assigned': 'open', 'Evidence approved': 'resolved', 'Duplicate confirmed': 'teal', 'Safety alert acknowledged': 'high', 'Priority override': 'medium', 'Case reopened': 'overdue', 'Config changed': 'neutral', 'User created': 'neutral', 'User updated': 'neutral', 'CSV imported': 'neutral', 'Complaint escalated': 'high' }

export default function AuditLog() {
  const { data } = useData(getAuditLog)
  const [q, setQ] = useState('')
  const [action, setAction] = useState('all')
  const [page, setPage] = useState(1)

  const actions = useMemo(() => [...new Set((data ?? []).map((a) => a.action))].sort(), [data])
  const list = useMemo(() => (data ?? []).filter((a) => (action === 'all' || a.action === action) && `${a.actor} ${a.details} ${a.entityId}`.toLowerCase().includes(q.toLowerCase())), [data, q, action])
  if (!data) return <Skeleton className="h-[600px]" />
  const pages = Math.max(1, Math.ceil(list.length / PAGE))
  const visible = list.slice((page - 1) * PAGE, page * PAGE)

  return (
    <div className="space-y-6">
      <PageHeader title="Audit Log" subtitle="Append-only record of status changes, reviews, overrides and configuration changes" icon={ScrollText}
        actions={<><button className="btn-outline py-2" onClick={() => downloadCsv('civicpulse-audit-log.csv', list, [{ label: 'Time', value: 'at' }, { label: 'Actor', value: 'actor' }, { label: 'Role', value: 'role' }, { label: 'Action', value: 'action' }, { label: 'Entity', value: 'entityId' }, { label: 'Details', value: 'details' }, { label: 'IP', value: 'ip' }])}><Download className="h-4 w-4" />Export</button></>} />
      <div className="card">
        <div className="flex flex-wrap gap-2 border-b border-slate-100 p-3">
          <label className="relative min-w-[220px] flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input className="input pl-9" placeholder="Search person, complaint ID or details" value={q} onChange={(e) => { setQ(e.target.value); setPage(1) }} />
          </label>
          <select className="input w-auto" aria-label="Filter by action" value={action} onChange={(e) => { setAction(e.target.value); setPage(1) }}>
            <option value="all">All actions</option>{actions.map((a) => <option key={a}>{a}</option>)}
          </select>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-left text-xs text-slate-500"><tr><th className="py-3 pl-5">Time</th><th className="px-3">Who</th><th className="px-3">Action</th><th className="px-3">Record</th><th className="px-3">Details</th><th className="px-3 pr-5">IP</th></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {visible.map((a) => (
                <tr key={a.id} className={a.id.startsWith('AU-N') ? 'bg-teal-50/50' : ''}>
                  <td className="whitespace-nowrap py-2.5 pl-5 text-xs text-slate-500">{fmtDateTime(a.at)}</td>
                  <td className="px-3"><p className="font-medium text-navy-900">{a.actor}</p><p className="text-[11px] capitalize text-slate-400">{a.role}</p></td>
                  <td className="px-3"><Badge tone={TONE[a.action] ?? 'neutral'}>{a.action}</Badge></td>
                  <td className="px-3 font-mono text-xs">{a.entityId}</td>
                  <td className="px-3 text-slate-600">{a.details}</td>
                  <td className="px-3 pr-5 font-mono text-[11px] text-slate-400">{a.ip}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="flex items-center justify-between border-t border-slate-100 px-5 py-3 text-sm text-slate-500">
          <span>{list.length} events · new entries are highlighted</span>
          <div className="flex items-center gap-1">
            <button className="btn-ghost px-2 py-1.5" disabled={page === 1} onClick={() => setPage((p) => p - 1)} aria-label="Previous"><ChevronLeft className="h-4 w-4" /></button>
            <span className="px-2 font-medium text-navy-900">{page} / {pages}</span>
            <button className="btn-ghost px-2 py-1.5" disabled={page === pages} onClick={() => setPage((p) => p + 1)} aria-label="Next"><ChevronRight className="h-4 w-4" /></button>
          </div>
        </div>
      </div>
    </div>
  )
}
