import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, Check, Info, Repeat, X } from 'lucide-react'
import PageHeader from '../../components/ui/PageHeader'
import Card from '../../components/ui/Card'
import Badge from '../../components/ui/Badge'
import Skeleton from '../../components/ui/Skeleton'
import StatCard from '../../components/ui/StatCard'
import EmptyState from '../../components/ui/EmptyState'
import { SimpleBar } from '../../components/charts/Charts'
import { useData } from '../../hooks'
import { useAuth } from '../../context/AuthContext'
import { useToast } from '../../context/ToastContext'
import { useFilters } from '../../context/FilterContext'
import { getComplaints, getLookups, getRecurrences, saveReview } from '../../services'
import { fmtDate } from '../../utils/format'

const WINDOWS = [7, 30, 90]

export default function Recurrence() {
  const { user, role } = useAuth()
  const toast = useToast()
  const { ward } = useFilters()
  const [version, setVersion] = useState(0)
  const [win, setWin] = useState(90)
  const rec = useData(getRecurrences, [version])
  const lookups = useData(getLookups)
  const closed = useData(() => getComplaints({ status: 'Closed' }), [])

  const links = useMemo(() => (rec.data ?? []).filter((r) => r.gapDays <= win && (ward === 'all' || r.ward === Number(ward))), [rec.data, win, ward])
  const byDept = useMemo(() => {
    if (!lookups.data || !closed.data) return []
    return lookups.data.departments.map((d) => {
      const n = links.filter((r) => r.department === d.id).length
      const base = closed.data.filter((c) => c.department === d.id).length
      return { name: d.name.split(' ')[0], 'Repeats per 100 closed': Math.round((n / (base || 1)) * 1000) / 10, count: n }
    })
  }, [links, lookups.data, closed.data])

  const review = (r, status) => {
    saveReview(r.id, { reviewStatus: status, reviewedBy: user.name })
    toast(status === 'Confirmed' ? `Repair failure confirmed for ${r.earlierId}` : `${r.id} marked as not related`, status === 'Confirmed' ? 'success' : 'info')
    setVersion((v) => v + 1)
  }

  if (!rec.data || !lookups.data) return <Skeleton className="h-[600px]" />
  const pending = links.filter((r) => r.reviewStatus === 'Pending').length
  const confirmed = links.filter((r) => r.reviewStatus === 'Confirmed').length
  const canReview = ['officer', 'reviewer', 'admin'].includes(role.key)

  return (
    <div className="space-y-6">
      <PageHeader title="Repeat Complaints" subtitle="Similar issues reported again near a location soon after it was marked resolved" icon={Repeat} />

      <div className="flex flex-wrap items-center gap-3">
        <span className="text-sm text-slate-500">Matching window after closure:</span>
        <div className="flex rounded-xl bg-white p-1 ring-1 ring-slate-200">
          {WINDOWS.map((w) => <button key={w} onClick={() => setWin(w)} className={`rounded-lg px-4 py-1.5 text-sm font-semibold ${win === w ? 'bg-navy-900 text-white' : 'text-slate-500'}`}>{w} days</button>)}
        </div>
        <span className="text-xs text-slate-400">Radius: same category within 100 m</span>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Repeat candidates" value={links.length} icon={Repeat} tone="amber" hint={`within ${win} days`} />
        <StatCard label="Awaiting review" value={pending} icon={Info} tone="navy" />
        <StatCard label="Confirmed repair failures" value={confirmed} icon={Check} tone="red" />
        <StatCard label="Repeat rate" value={`${closed.data ? Math.round((links.length / closed.data.length) * 1000) / 10 : '–'}%`} icon={Repeat} tone="violet" hint="of closed complaints" />
      </div>

      <div className="grid gap-6 xl:grid-cols-[1fr_380px]">
        <Card title="Candidate links" subtitle="Earlier closed complaint → newer report at the same spot" bodyClass="p-0">
          {links.length === 0 ? <EmptyState title="No repeats in this window" /> : (
            <ul className="divide-y divide-slate-100">
              {links.slice().sort((a, b) => new Date(b.laterCreatedAt) - new Date(a.laterCreatedAt)).map((r) => {
                const cat = lookups.data.category[r.category]
                return (
                  <li key={r.id} className="flex flex-col gap-3 p-4 md:flex-row md:items-center">
                    <div className="flex-1">
                      <div className="flex flex-wrap items-center gap-2 text-sm">
                        <Link to={`/app/complaints/${r.earlierId}`} className="font-mono text-xs text-teal-700 hover:underline">{r.earlierId}</Link>
                        <span className="text-xs text-slate-400">closed {fmtDate(r.earlierClosedAt)}</span>
                        <ArrowRight className="h-3.5 w-3.5 text-slate-400" />
                        <Link to={`/app/complaints/${r.laterId}`} className="font-mono text-xs text-teal-700 hover:underline">{r.laterId}</Link>
                        <span className="text-xs text-slate-400">reported {fmtDate(r.laterCreatedAt)}</span>
                      </div>
                      <p className="mt-1 flex items-center gap-1.5 font-medium text-navy-900"><span className="h-2 w-2 rounded-full" style={{ background: cat.color }} />{cat.name} · {r.wardName}</p>
                      <p className="text-xs text-slate-500">{r.rationale}</p>
                    </div>
                    <div className="flex items-center gap-2">
                      <Badge tone={r.gapDays <= 7 ? 'high' : r.gapDays <= 30 ? 'medium' : 'neutral'}>{r.gapDays} days later</Badge>
                      {r.reviewStatus === 'Pending' && canReview ? (
                        <>
                          <button className="btn-outline px-3 py-1.5 text-xs" onClick={() => review(r, 'Not related')}><X className="h-3.5 w-3.5" />Not related</button>
                          <button className="btn-primary px-3 py-1.5 text-xs" onClick={() => review(r, 'Confirmed')}><Check className="h-3.5 w-3.5" />Confirm</button>
                        </>
                      ) : <Badge tone={r.reviewStatus === 'Confirmed' ? 'overdue' : r.reviewStatus === 'Pending' ? 'open' : 'neutral'}>{r.reviewStatus}</Badge>}
                    </div>
                  </li>
                )
              })}
            </ul>
          )}
        </Card>
        <div className="space-y-6">
          <Card title="Repair effectiveness by department" subtitle="Repeat candidates per 100 closed complaints">
            <SimpleBar data={byDept} xKey="name" bars={[{ key: 'Repeats per 100 closed', name: 'Repeats per 100 closed', color: '#F59E0B' }]} height={240} />
          </Card>
          <div className="rounded-2xl bg-amber-50 p-4 text-sm text-amber-900 ring-1 ring-amber-200">
            <strong>Candidate signal, not proof.</strong> A repeat may mean poor repair quality, but it could also be a new, unrelated problem. A reviewer decides, and every decision is logged.
          </div>
        </div>
      </div>
    </div>
  )
}
