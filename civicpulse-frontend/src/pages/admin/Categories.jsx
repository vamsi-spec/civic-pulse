import { useEffect, useState } from 'react'
import { RotateCcw, Save, ShieldAlert, Tags } from 'lucide-react'
import PageHeader from '../../components/ui/PageHeader'
import Skeleton from '../../components/ui/Skeleton'
import { useData } from '../../hooks'
import { useAuth } from '../../context/AuthContext'
import { useToast } from '../../context/ToastContext'
import { getCategories, getLookups, load, logAudit, saveCategories } from '../../services'
import { fmtHours } from '../../utils/format'

export default function Categories() {
  const { user, role } = useAuth()
  const toast = useToast()
  const cats = useData(getCategories)
  const lookups = useData(getLookups)
  const [rows, setRows] = useState(null)
  useEffect(() => { if (cats.data && !rows) setRows(cats.data) }, [cats.data, rows])

  if (!rows || !lookups.data) return <Skeleton className="h-[500px]" />
  const changed = JSON.stringify(rows) !== JSON.stringify(cats.data)
  const set = (id, k, v) => setRows((r) => r.map((c) => (c.id === id ? { ...c, [k]: v } : c)))

  const save = async () => {
    const diffs = rows.filter((r, i) => JSON.stringify(r) !== JSON.stringify(cats.data[i])).map((r) => r.name)
    try { await saveCategories(rows) } catch { return }
    logAudit({ actor: user.name, role: role.key, action: 'Config changed', details: `Updated categories: ${diffs.join(', ')}` })
    toast(`Saved changes to ${diffs.length} categories. New complaints use the new deadlines.`)
  }
  const reset = async () => { const base = await load('categories.json'); setRows(base) }

  return (
    <div className="space-y-6">
      <PageHeader title="Categories & SLAs" subtitle="Issue types, severity used in the priority score, resolution deadlines and safety routing" icon={Tags}
        actions={<><button className="btn-ghost py-2" onClick={reset}><RotateCcw className="h-4 w-4" />Defaults</button><button className="btn-primary py-2" disabled={!changed} onClick={save}><Save className="h-4 w-4" />Save changes</button></>} />
      <div className="card overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-left text-xs text-slate-500">
            <tr><th className="py-3 pl-5">Category</th><th className="px-3">Department</th><th className="px-3">Severity (0–1)</th><th className="px-3">Deadline (SLA)</th><th className="px-3 pr-5">Safety route</th></tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {rows.map((c) => (
              <tr key={c.id} className={c.safety ? 'bg-red-50/40' : ''}>
                <td className="py-3 pl-5"><span className="flex items-center gap-2 font-medium text-navy-900"><span className="h-3 w-3 rounded-full" style={{ background: c.color }} />{c.name}</span></td>
                <td className="px-3 text-slate-600">{lookups.data.department[c.dept].name}</td>
                <td className="px-3">
                  <div className="flex items-center gap-3">
                    <input type="range" min="0.1" max="1" step="0.1" value={c.severity} onChange={(e) => set(c.id, 'severity', Number(e.target.value))} className="w-28 accent-teal-600" aria-label={`${c.name} severity`} />
                    <span className="w-8 tabular-nums font-semibold text-navy-900">{c.severity.toFixed(1)}</span>
                  </div>
                </td>
                <td className="px-3">
                  <div className="flex items-center gap-2">
                    <input type="number" min="1" max="720" className="input w-24 py-1.5" value={c.slaHours} onChange={(e) => set(c.id, 'slaHours', Math.max(1, Number(e.target.value)))} aria-label={`${c.name} deadline in hours`} />
                    <span className="text-xs text-slate-500">hours ({fmtHours(c.slaHours)})</span>
                  </div>
                </td>
                <td className="px-3 pr-5">
                  <label className="flex items-center gap-2 text-sm">
                    <input type="checkbox" className="h-4 w-4 accent-red-600" checked={c.safety} onChange={(e) => set(c.id, 'safety', e.target.checked)} />
                    {c.safety && <span className="flex items-center gap-1 text-xs font-semibold text-red-700"><ShieldAlert className="h-3.5 w-3.5" />Urgent queue</span>}
                  </label>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-xs text-slate-500">Safety categories bypass the priority score and raise an immediate alert. Changes are recorded in the audit log.</p>
    </div>
  )
}
