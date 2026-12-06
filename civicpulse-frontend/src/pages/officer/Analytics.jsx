import { useMemo, useState } from 'react'
import { ArrowDown, ArrowUp, BarChart3, Download } from 'lucide-react'
import PageHeader from '../../components/ui/PageHeader'
import Card from '../../components/ui/Card'
import Skeleton from '../../components/ui/Skeleton'
import { SimpleBar } from '../../components/charts/Charts'
import { useData } from '../../hooks'
import { useFilters, DATE_RANGES } from '../../context/FilterContext'
import { getByDepartment, getByWard, getComplaints, getLookups } from '../../services'
import { fmtHours, fmtNum } from '../../utils/format'
import { downloadCsv } from '../../utils/csv'

const median = (a) => { if (!a.length) return 0; const s = [...a].sort((x, y) => x - y); const m = s.length >> 1; return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2 }

export default function Analytics() {
  const { ward, days } = useFilters()
  const rangeLabel = DATE_RANGES.find((r) => r.days === days)?.label
  const depts = useData(() => getByDepartment({ ward, days }), [ward, days])
  const wards = useData(() => getByWard({ days }), [days])
  const list = useData(() => getComplaints({ ward, days }), [ward, days])
  const lookups = useData(getLookups)
  const [sort, setSort] = useState({ key: 'overduePct', dir: 'desc' })

  const byCategory = useMemo(() => {
    if (!list.data || !lookups.data) return []
    return lookups.data.categories.map((c) => {
      const res = list.data.filter((x) => x.category === c.id && x.resolutionHours != null).map((x) => x.resolutionHours)
      return { name: c.name, median: Math.round(median(res)), sla: c.slaHours }
    }).filter((x) => x.median > 0).sort((a, b) => b.median / b.sla - a.median / a.sla)
  }, [list.data, lookups.data])

  const wardRows = useMemo(() => {
    if (!wards.data) return []
    const rows = wards.data.map((w) => ({ ...w, per1000: Math.round((w.count / w.population) * 10000) / 10 }))
    const m = sort.dir === 'asc' ? 1 : -1
    return rows.sort((a, b) => (a[sort.key] > b[sort.key] ? m : -m))
  }, [wards.data, sort])

  const Th = ({ k, children }) => (
    <th className="px-3 py-3 text-right first:text-left">
      <button className="inline-flex items-center gap-1 hover:text-navy-900" onClick={() => setSort((s) => ({ key: k, dir: s.key === k && s.dir === 'desc' ? 'asc' : 'desc' }))}>
        {children}{sort.key === k && (sort.dir === 'desc' ? <ArrowDown className="h-3 w-3" /> : <ArrowUp className="h-3 w-3" />)}
      </button>
    </th>
  )

  const exportWards = () => downloadCsv('civicpulse-ward-performance.csv', wardRows, [
    { label: 'Ward', value: 'ward' }, { label: 'Name', value: 'name' }, { label: 'Population', value: 'population' },
    { label: 'Complaints', value: 'count' }, { label: 'Per 1000 residents', value: 'per1000' }, { label: 'Open', value: 'open' },
    { label: 'Overdue %', value: 'overduePct' }, { label: 'Median resolution (h)', value: 'medianResolutionHours' },
  ])

  return (
    <div className="space-y-6">
      <PageHeader title="Wards & Departments" subtitle={`Backlog, deadlines and resolution times, ${rangeLabel?.toLowerCase()}`} icon={BarChart3} />

      {!depts.data ? <Skeleton className="h-36" /> : (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
          {depts.data.map((d) => (
            <div key={d.id} className="card p-4">
              <p className="text-sm font-semibold text-navy-900">{d.name}</p>
              <p className="text-[11px] text-slate-400">Head: {d.head}</p>
              <div className="mt-3 grid grid-cols-2 gap-2 text-center">
                <div className="rounded-lg bg-slate-50 py-2"><p className="text-lg font-bold text-navy-900">{d.open}</p><p className="text-[10px] text-slate-500">open</p></div>
                <div className="rounded-lg bg-rose-50 py-2"><p className="text-lg font-bold text-rose-600">{d.overdueOpen}</p><p className="text-[10px] text-rose-600">overdue</p></div>
              </div>
              <div className="mt-3 flex justify-between text-xs text-slate-500"><span>Median fix</span><span className="font-semibold text-navy-900">{fmtHours(d.medianResolutionHours)}</span></div>
              <div className="mt-1 flex justify-between text-xs text-slate-500"><span>Missed deadline</span><span className="font-semibold text-navy-900">{d.overduePct}%</span></div>
            </div>
          ))}
        </div>
      )}

      <div className="grid gap-6 xl:grid-cols-2">
        <Card title="Open backlog by department" subtitle="Open complaints split by whether they are past the deadline">
          {depts.data ? (
            <SimpleBar
              data={depts.data.map((d) => ({ name: d.name.split(' ')[0], 'On time': d.open - d.overdueOpen, Overdue: d.overdueOpen }))}
              xKey="name"
              bars={[{ key: 'On time', name: 'On time', color: '#2F6DB5', stack: 'a' }, { key: 'Overdue', name: 'Overdue', color: '#F43F5E', stack: 'a' }]}
            />
          ) : <Skeleton className="h-64" />}
        </Card>
        <Card title="Median resolution time vs deadline" subtitle="Hours, by issue type (slowest relative to SLA first)">
          {byCategory.length ? (
            <SimpleBar data={byCategory} xKey="name" layout="vertical" height={300}
              bars={[{ key: 'median', name: 'Median hours to resolve', color: '#1B2733' }, { key: 'sla', name: 'SLA hours', color: '#CBD5E1' }]} />
          ) : <Skeleton className="h-64" />}
        </Card>
      </div>

      <Card title="Ward performance" subtitle="Click a column to sort. Rates per 1,000 residents make wards of different sizes comparable." action={<button className="btn-outline py-1.5 text-xs" onClick={exportWards}><Download className="h-3.5 w-3.5" />CSV</button>} bodyClass="p-0">
        {!wards.data ? <div className="p-5"><Skeleton className="h-96" /></div> : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 text-xs tracking-wide text-slate-500">
                <tr><Th k="ward">Ward</Th><Th k="population">Population</Th><Th k="count">Complaints</Th><Th k="per1000">Per 1,000</Th><Th k="open">Open</Th><Th k="overduePct">Overdue %</Th><Th k="medianResolutionHours">Median fix</Th></tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {wardRows.map((w) => (
                  <tr key={w.ward} className={`hover:bg-slate-50 ${String(w.ward) === String(ward) ? 'bg-teal-50/60' : ''}`}>
                    <td className="px-3 py-2.5 pl-5 font-medium text-navy-900">{w.ward} · {w.name}</td>
                    <td className="px-3 py-2.5 text-right tabular-nums">{fmtNum(w.population)}</td>
                    <td className="px-3 py-2.5 text-right tabular-nums">{w.count}</td>
                    <td className="px-3 py-2.5 text-right tabular-nums">{w.per1000}</td>
                    <td className="px-3 py-2.5 text-right tabular-nums">{w.open}</td>
                    <td className="px-3 py-2.5">
                      <div className="flex items-center justify-end gap-2">
                        <div className="h-1.5 w-20 rounded-full bg-slate-100"><div className={`h-1.5 rounded-full ${w.overduePct > 40 ? 'bg-rose-500' : w.overduePct > 25 ? 'bg-amber-400' : 'bg-emerald-500'}`} style={{ width: `${Math.min(100, w.overduePct)}%` }} /></div>
                        <span className="w-12 text-right tabular-nums">{w.overduePct}%</span>
                      </div>
                    </td>
                    <td className="px-3 py-2.5 pr-5 text-right tabular-nums">{fmtHours(w.medianResolutionHours)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  )
}
