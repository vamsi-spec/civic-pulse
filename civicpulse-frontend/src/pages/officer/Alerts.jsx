import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowUpRight, BellRing, Check, CheckCheck, Clock, Flame, Flag, ShieldAlert } from 'lucide-react'
import PageHeader from '../../components/ui/PageHeader'
import Badge from '../../components/ui/Badge'
import Skeleton from '../../components/ui/Skeleton'
import EmptyState from '../../components/ui/EmptyState'
import { useData } from '../../hooks'
import { useAuth } from '../../context/AuthContext'
import { useToast } from '../../context/ToastContext'
import { useFilters } from '../../context/FilterContext'
import { getAlerts, getLookups, saveReview } from '../../services'
import { fmtDateTime, timeAgo } from '../../utils/format'

const TABS = [
  { key: 'Safety', label: 'Public safety', icon: ShieldAlert },
  { key: 'Overdue', label: 'Overdue', icon: Clock },
  { key: 'Cluster', label: 'Hotspot backlog', icon: Flame },
]
const STATUS_TONE = { New: 'high', Acknowledged: 'medium', Escalated: 'progress', Resolved: 'resolved' }

export default function Alerts() {
  const { user } = useAuth()
  const toast = useToast()
  const { ward } = useFilters()
  const [version, setVersion] = useState(0)
  const [tab, setTab] = useState('Safety')
  const [hideDone, setHideDone] = useState(true)
  const alerts = useData(getAlerts, [version])
  const lookups = useData(getLookups)

  const scoped = useMemo(() => (alerts.data ?? []).filter((a) => ward === 'all' || a.ward === Number(ward)), [alerts.data, ward])
  const counts = useMemo(() => Object.fromEntries(TABS.map((t) => [t.key, scoped.filter((a) => a.type === t.key && a.status !== 'Resolved').length])), [scoped])

  const act = (a, status) => {
    saveReview(a.id, { status, handledBy: user.name })
    toast(`${a.id} ${status.toLowerCase()}`, status === 'Escalated' ? 'info' : 'success')
    setVersion((v) => v + 1)
  }

  if (!alerts.data || !lookups.data) return <Skeleton className="h-[600px]" />
  const list = scoped
    .filter((a) => a.type === tab && (!hideDone || a.status !== 'Resolved'))
    .sort((a, b) => (tab === 'Overdue' ? (b.overdueHours ?? 0) - (a.overdueHours ?? 0) : new Date(b.createdAt) - new Date(a.createdAt)))

  return (
    <div className="space-y-6">
      <PageHeader title="Alerts" subtitle="Safety hazards follow their own path with short deadlines. Overdue cases are escalated when they pass their SLA." icon={BellRing} />

      <div className="grid gap-4 sm:grid-cols-3">
        {TABS.map((t) => (
          <button key={t.key} onClick={() => setTab(t.key)} className={`card flex items-center gap-4 p-4 text-left transition ${tab === t.key ? 'ring-2 ring-teal-500' : 'hover:border-slate-400'}`}>
            <div className={`grid h-11 w-11 place-items-center rounded-xl ${t.key === 'Safety' ? 'bg-red-50 text-red-600' : t.key === 'Overdue' ? 'bg-amber-50 text-amber-600' : 'bg-violet-50 text-violet-600'}`}><t.icon className="h-5 w-5" /></div>
            <div><p className="text-sm text-slate-500">{t.label}</p><p className="text-2xl font-bold text-navy-900">{counts[t.key]}</p></div>
          </button>
        ))}
      </div>

      <div className="flex items-center justify-between">
        <h2 className="font-semibold text-navy-900">{TABS.find((t) => t.key === tab).label} alerts</h2>
        <label className="flex items-center gap-2 text-sm text-slate-600"><input type="checkbox" className="h-4 w-4 accent-teal-600" checked={hideDone} onChange={(e) => setHideDone(e.target.checked)} />Hide resolved</label>
      </div>

      {list.length === 0 ? <div className="card"><EmptyState icon={CheckCheck} title="No alerts" text="Nothing needs attention in this category." /></div> : (
        <div className="space-y-3">
          {list.map((a) => {
            const cat = lookups.data.category[a.category]
            const safety = a.type === 'Safety'
            return (
              <div key={a.id} className={`card flex flex-col gap-4 p-4 md:flex-row md:items-center ${safety && a.status === 'New' ? 'border-red-200 bg-red-50/40' : ''}`}>
                <div className={`grid h-10 w-10 shrink-0 place-items-center rounded-xl ${safety ? 'bg-red-600 text-white' : a.type === 'Overdue' ? 'bg-amber-100 text-amber-700' : 'bg-violet-100 text-violet-700'}`}>
                  {safety ? <ShieldAlert className="h-5 w-5" /> : a.type === 'Overdue' ? <Clock className="h-5 w-5" /> : <Flame className="h-5 w-5" />}
                </div>
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-xs text-slate-500">{a.id}</span>
                    <Badge tone={STATUS_TONE[a.status]}>{a.status}</Badge>
                    {safety && <span className="text-xs font-semibold text-red-700">Respond within {a.slaHours} h</span>}
                  </div>
                  <p className="mt-0.5 font-semibold text-navy-900">{cat.name} · Ward {a.ward} {a.wardName}</p>
                  <p className="text-sm text-slate-600">{a.reason}</p>
                  <p className="text-xs text-slate-400">Raised {timeAgo(a.createdAt)} · {fmtDateTime(a.createdAt)}{a.handledBy ? ` · last action by ${a.handledBy}` : ''}</p>
                </div>
                <div className="flex flex-wrap gap-2">
                  {a.complaintId && <Link to={`/app/complaints/${a.complaintId}`} className="btn-ghost py-2 text-sm">Open <ArrowUpRight className="h-4 w-4" /></Link>}
                  {a.hotspotId && <Link to="/app/hotspots" className="btn-ghost py-2 text-sm">{a.hotspotId} <ArrowUpRight className="h-4 w-4" /></Link>}
                  {a.status === 'New' && <button className="btn-outline py-2" onClick={() => act(a, 'Acknowledged')}><Check className="h-4 w-4" />Acknowledge</button>}
                  {a.status !== 'Escalated' && a.status !== 'Resolved' && <button className="btn py-2 bg-rose-600 text-white hover:bg-rose-700" onClick={() => act(a, 'Escalated')}><Flag className="h-4 w-4" />Escalate</button>}
                  {a.status !== 'Resolved' && <button className="btn-teal py-2" onClick={() => act(a, 'Resolved')}><CheckCheck className="h-4 w-4" />Resolve</button>}
                </div>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
