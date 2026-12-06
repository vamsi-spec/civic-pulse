import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Mail, MessageSquareText, RefreshCw, RotateCcw, Send } from 'lucide-react'
import PageHeader from '../../components/ui/PageHeader'
import Badge from '../../components/ui/Badge'
import Skeleton from '../../components/ui/Skeleton'
import EmptyState from '../../components/ui/EmptyState'
import { useData } from '../../hooks'
import { useToast } from '../../context/ToastContext'
import { getOutbox, isLive, retryMessage } from '../../services'
import { fmtDateTime } from '../../utils/format'

const TONE = { sent: 'resolved', queued: 'open', failed: 'overdue' }

export default function Outbox() {
  const toast = useToast()
  const [filters, setFilters] = useState({ status: '', channel: '', complaint: '' })
  const [version, setVersion] = useState(0)
  const [open, setOpen] = useState(null)
  const data = useData(() => (isLive ? getOutbox(filters) : Promise.resolve(null)), [filters.status, filters.channel, filters.complaint, version])

  if (!isLive) return <div className="card"><EmptyState icon={Send} title="The outbox needs the CivicPulse server" text="SMS and email are sent by the server." /></div>
  const set = (k) => (e) => setFilters((f) => ({ ...f, [k]: e.target.value }))
  const retry = async (m) => {
    try { await retryMessage(m.id); toast('Queued again: the worker sends it within a minute'); setVersion((v) => v + 1) } catch { /* banner */ }
  }
  const counts = data.data?.counts ?? {}

  return (
    <div className="space-y-6">
      <PageHeader title="Message Outbox" icon={Send}
        subtitle="Every SMS and email, with delivery status. Failed sends are retried after 1, 5, 15 and 60 minutes."
        actions={<button className="btn-outline py-2" onClick={() => setVersion((v) => v + 1)}><RefreshCw className="h-4 w-4" />Refresh</button>} />

      <div className="grid gap-4 sm:grid-cols-3">
        {['queued', 'sent', 'failed'].map((s) => (
          <button key={s} onClick={() => setFilters((f) => ({ ...f, status: f.status === s ? '' : s }))}
            className={`card p-4 text-left ${filters.status === s ? 'ring-2 ring-teal-500' : ''}`}>
            <p className="text-xs capitalize text-slate-500">{s}</p>
            <p className={`text-2xl font-bold ${s === 'failed' && counts[s] ? 'text-rose-700' : 'text-navy-900'}`}>{counts[s] ?? '–'}</p>
          </button>
        ))}
      </div>

      <div className="card flex flex-wrap gap-3 p-4">
        <select className="input w-40" value={filters.channel} onChange={set('channel')} aria-label="Channel">
          <option value="">SMS and email</option><option value="sms">SMS only</option><option value="email">Email only</option>
        </select>
        <select className="input w-40" value={filters.status} onChange={set('status')} aria-label="Status">
          <option value="">Any status</option><option value="queued">Queued</option><option value="sent">Sent</option><option value="failed">Failed</option>
        </select>
        <input className="input w-48 font-mono uppercase" aria-label="Complaint ID" placeholder="Complaint ID" value={filters.complaint} onChange={set('complaint')} />
      </div>

      {!data.data ? <Skeleton className="h-96" /> : data.data.items.length === 0 ? (
        <div className="card"><EmptyState icon={Send} title="No messages" text="Messages appear here as soon as something is sent." /></div>
      ) : (
        <div className="card overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr className="text-left text-xs text-slate-500"><th className="px-4 py-3">When</th><th>To</th><th>Message</th><th>Complaint</th><th>Status</th><th className="pr-4" /></tr></thead>
            <tbody>
              {data.data.items.map((m) => (
                <tr key={m.id} className="border-t border-slate-100 align-top">
                  <td className="whitespace-nowrap px-4 py-3 text-xs text-slate-500">{fmtDateTime(m.createdAt)}</td>
                  <td className="py-3"><span className="flex items-center gap-1.5">{m.channel === 'sms' ? <MessageSquareText className="h-4 w-4 text-slate-400" /> : <Mail className="h-4 w-4 text-slate-400" />}<span className="font-mono text-xs">{m.to}</span></span></td>
                  <td className="max-w-md py-3">
                    <button className="text-left" onClick={() => setOpen(open === m.id ? null : m.id)}>
                      <span className="font-medium text-navy-900">{m.subject ?? m.template}</span>{m.language === 'te' && <span className="ml-1 text-xs text-slate-400">Telugu</span>}
                      <span className={`block text-xs text-slate-500 ${open === m.id ? 'whitespace-pre-wrap' : 'truncate'}`}>{m.body}</span>
                    </button>
                  </td>
                  <td className="py-3">{m.complaint ? <Link className="font-mono text-xs text-teal-700 hover:underline" to={`/app/complaints/${m.complaint}`}>{m.complaint}</Link> : '–'}</td>
                  <td className="py-3">
                    <Badge tone={TONE[m.status]}>{m.status}</Badge>
                    <span className="mt-1 block text-[11px] text-slate-400">
                      {m.status === 'sent' ? `${fmtDateTime(m.sentAt)} · ${m.providerRef}` : m.status === 'queued' && m.attempts ? `try ${m.attempts + 1} at ${fmtDateTime(m.nextAttemptAt)}` : `${m.attempts} attempt${m.attempts === 1 ? '' : 's'}`}
                    </span>
                    {m.error && <span className="block max-w-xs text-[11px] text-rose-600">{m.error}</span>}
                  </td>
                  <td className="py-3 pr-4">{m.status === 'failed' && <button className="btn-ghost px-2 py-1 text-xs" onClick={() => retry(m)}><RotateCcw className="h-3.5 w-3.5" />Retry</button>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
