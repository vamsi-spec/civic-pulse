import { useState } from 'react'
import { Link } from 'react-router-dom'
import { FileDown, FileSpreadsheet, FileText } from 'lucide-react'
import PageHeader from '../../components/ui/PageHeader'
import Card from '../../components/ui/Card'
import Skeleton from '../../components/ui/Skeleton'
import EmptyState from '../../components/ui/EmptyState'
import { useData } from '../../hooks'
import { useAuth } from '../../context/AuthContext'
import { useToast } from '../../context/ToastContext'
import { appNow, downloadSlaReport, getLookups, getSlaReport, isLive } from '../../services'

const thisMonth = () => appNow().toISOString().slice(0, 7)
const show = (v, suffix = '') => (v == null ? '–' : `${v}${suffix}`)

export default function Reports() {
  const { role } = useAuth()
  const toast = useToast()
  const [month, setMonth] = useState(() => new URLSearchParams(window.location.search).get('month') || thisMonth())
  const [department, setDepartment] = useState('all')
  const [busy, setBusy] = useState(null)
  const lookups = useData(getLookups)
  const report = useData(() => (isLive ? getSlaReport({ month, department }) : Promise.resolve(null)), [month, department])

  if (!isLive) {
    return (
      <div className="card"><EmptyState icon={FileText} title="Reports need the CivicPulse server" text="SLA reports are built from live complaint data." /></div>
    )
  }
  const download = async (kind) => {
    setBusy(kind)
    try { toast(`Downloaded ${await downloadSlaReport({ month, department }, kind)}`) } catch { /* banner explains */ } finally { setBusy(null) }
  }
  const r = report.data
  const o = r?.overall
  const departments = Object.entries(lookups.data?.department ?? {})

  return (
    <div className="space-y-6">
      <PageHeader title="SLA Reports" icon={FileText}
        subtitle="Deadline performance by department, ward and category. The commissioner receives last month's PDF on the 1st."
        actions={<>
          <button className="btn-outline py-2" disabled={!!busy || !r} onClick={() => download('xlsx')}><FileSpreadsheet className="h-4 w-4" />{busy === 'xlsx' ? 'Preparing…' : 'Excel'}</button>
          <button className="btn-primary py-2" disabled={!!busy || !r} onClick={() => download('pdf')}><FileDown className="h-4 w-4" />{busy === 'pdf' ? 'Preparing…' : 'PDF'}</button>
        </>} />

      <div className="card flex flex-wrap items-end gap-4 p-4">
        <label className="text-sm"><span className="mb-1 block font-medium text-navy-900">Month</span>
          <input type="month" className="input w-44" value={month} max={thisMonth()} onChange={(e) => e.target.value && setMonth(e.target.value)} />
        </label>
        {role.key !== 'reviewer' && (
          <label className="text-sm"><span className="mb-1 block font-medium text-navy-900">Department</span>
            <select className="input w-56" value={department} onChange={(e) => setDepartment(e.target.value)}>
              <option value="all">All departments</option>
              {departments.map(([code, d]) => <option key={code} value={code}>{d.name}</option>)}
            </select>
          </label>
        )}
        {r && <p className="text-xs text-slate-500">{r.title}</p>}
      </div>

      {report.loading || !r ? <Skeleton className="h-96" /> : o.total === 0 ? (
        <div className="card"><EmptyState icon={FileText} title="No complaints in this period" text="Pick another month or department." /></div>
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
            <Tile label="Complaints" value={o.total} note={`${o.resolved} resolved · ${o.open} open`} />
            <Tile label="Resolved on time" value={show(o.onTimePct, '%')} note={`${o.onTime} of ${o.resolved} resolved`} tone={o.onTimePct >= 80 ? 'good' : 'bad'} />
            <Tile label="Past deadline" value={o.breached} note={`${show(o.breachPct, '%')} of complaints`} tone={o.breachPct > 20 ? 'bad' : 'good'} />
            <Tile label="Escalated" value={o.level2} note={`${o.level3} reached the commissioner`} />
            <Tile label="Citizen rating" value={show(o.avgRating)} note={`${o.ratings} ratings · ${o.reopened} reopened`} />
          </div>
          <Card title="By department"><Table rows={r.byDepartment} /></Card>
          <div className="grid gap-6 xl:grid-cols-2">
            <Card title="Wards with the most breaches"><Table rows={r.byWard.slice(0, 12)} compact /></Card>
            <Card title="By category"><Table rows={r.byCategory} compact /></Card>
          </div>
          <Card title="Longest overdue" subtitle="Complaints that missed their deadline, latest first by hours late">
            {r.breaches.length === 0 ? <p className="text-sm text-slate-500">No deadline was missed.</p> : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead><tr className="text-left text-xs text-slate-500"><th className="py-2">Complaint</th><th>Category</th><th>Ward</th><th>Status</th><th className="text-right">Hours late</th><th className="text-right">Level</th></tr></thead>
                  <tbody>{r.breaches.slice(0, 30).map((b) => (
                    <tr key={b.code} className="border-t border-slate-100">
                      <td className="py-2"><Link className="font-mono text-xs text-teal-700 hover:underline" to={`/app/complaints/${b.code}`}>{b.code}</Link></td>
                      <td>{b.category}</td><td>{b.ward} {b.wardName}</td><td>{b.status}</td>
                      <td className="text-right tabular-nums">{b.hoursLate}</td><td className="text-right">{b.level || '–'}</td>
                    </tr>
                  ))}</tbody>
                </table>
              </div>
            )}
          </Card>
        </>
      )}
    </div>
  )
}

function Tile({ label, value, note, tone }) {
  const color = tone === 'good' ? 'text-emerald-700' : tone === 'bad' ? 'text-rose-700' : 'text-navy-900'
  return (
    <div className="card p-4">
      <p className="text-xs text-slate-500">{label}</p>
      <p className={`mt-1 text-2xl font-bold ${color}`}>{value}</p>
      <p className="text-[11px] text-slate-400">{note}</p>
    </div>
  )
}

function Table({ rows, compact }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead><tr className="text-left text-xs text-slate-500">
          <th className="py-2">Name</th><th className="text-right">Complaints</th><th className="text-right">On time</th><th className="text-right">Breached</th>
          {!compact && <><th className="text-right">Avg hours</th><th className="text-right">Escalated</th><th className="text-right">Reopened</th></>}
          <th className="text-right">Rating</th>
        </tr></thead>
        <tbody>{rows.map((m) => (
          <tr key={m.id} className="border-t border-slate-100">
            <td className="py-2 font-medium text-navy-900">{typeof m.id === 'number' ? `${m.id} ${m.name}` : m.name}</td>
            <td className="text-right tabular-nums">{m.total}</td>
            <td className="text-right tabular-nums">{show(m.onTimePct, '%')}</td>
            <td className="text-right tabular-nums">{m.breached}</td>
            {!compact && <><td className="text-right tabular-nums">{show(m.avgResolutionHours)}</td><td className="text-right tabular-nums">{m.level2}</td><td className="text-right tabular-nums">{m.reopened}</td></>}
            <td className="text-right tabular-nums">{show(m.avgRating)}</td>
          </tr>
        ))}</tbody>
      </table>
    </div>
  )
}
