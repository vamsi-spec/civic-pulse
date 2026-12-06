import { useMemo, useState } from 'react'
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { EyeOff, Info, Scale } from 'lucide-react'
import PageHeader from '../../components/ui/PageHeader'
import Card from '../../components/ui/Card'
import Badge from '../../components/ui/Badge'
import Skeleton from '../../components/ui/Skeleton'
import CityMap, { scaleColor, GVMC_CENTER } from '../../components/map/CityMap'
import { useData } from '../../hooks'
import { getEquity, getWardsGeo } from '../../services'
import { fmtHours, fmtNum, wardLabel } from '../../utils/format'

const METRICS = [
  { key: 'per1000', label: 'Complaints per 1,000 residents', fmt: (v) => v.toFixed(2) },
  { key: 'medianResolutionHours', label: 'Median resolution time', fmt: (v) => fmtHours(v) },
  { key: 'overduePct', label: 'Missed deadlines (%)', fmt: (v) => `${v}%` },
]

export default function Equity() {
  const eq = useData(getEquity)
  const geo = useData(getWardsGeo)
  const [metric, setMetric] = useState('per1000')
  const m = METRICS.find((x) => x.key === metric)

  const values = useMemo(() => eq.data && Object.fromEntries(eq.data.wards.map((w) => [w.ward, w[metric]])), [eq.data, metric])
  const lorenz = useMemo(() => {
    if (!eq.data) return []
    const w = [...eq.data.wards].sort((a, b) => a.per1000 - b.per1000)
    const popT = w.reduce((s, x) => s + x.population, 0), cT = w.reduce((s, x) => s + x.complaints, 0)
    let p = 0, c = 0
    return [{ pop: 0, share: 0, equal: 0 }, ...w.map((x) => { p += x.population; c += x.complaints; return { pop: Math.round((p / popT) * 100), share: Math.round((c / cT) * 100), equal: Math.round((p / popT) * 100) } })]
  }, [eq.data])

  if (!eq.data || !geo.data) return <Skeleton className="h-[600px]" />
  const { summary, wards } = eq.data
  const blind = wards.filter((w) => w.blindSpot)
  const max = Math.max(...Object.values(values))

  return (
    <div className="space-y-6">
      <PageHeader title="Service Fairness" subtitle="Do some wards report less, wait longer, or miss more deadlines? Indicators to prompt review, not conclusions" icon={Scale} />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <GiniCard label="Gini · complaints per 1,000" value={summary.giniPer1000} />
        <GiniCard label="Gini · median resolution time" value={summary.giniResolution} />
        <div className="card p-4"><p className="text-xs text-slate-500">City average</p><p className="text-2xl font-bold text-navy-900">{summary.avgPer1000}</p><p className="text-[11px] text-slate-400">complaints per 1,000 residents (12 months)</p></div>
        <div className="card p-4"><p className="text-xs text-slate-500">Possible blind spots</p><p className="text-2xl font-bold text-amber-600">{summary.blindSpots} wards</p><p className="text-[11px] text-slate-400">low reporting despite high need indicators</p></div>
      </div>

      <div className="grid gap-6 xl:grid-cols-[1fr_380px]">
        <Card title={m.label} subtitle="Darker wards have higher values. Switch the measure on the right."
          action={<select className="input w-auto py-1.5 text-xs" aria-label="Measure shown on the map" value={metric} onChange={(e) => setMetric(e.target.value)}>{METRICS.map((x) => <option key={x.key} value={x.key}>{x.label}</option>)}</select>}
          bodyClass="p-3">
          <CityMap key={metric} wardsGeo={geo.data} wardValues={values} showComplaints={false} showHotspots={false} height={440} center={GVMC_CENTER} zoom={11} />
          <div className="mt-3 flex items-center gap-2 px-2 text-[11px] text-slate-500">
            <span>Low</span>
            {[0, 0.2, 0.4, 0.6, 0.8, 1].map((t) => <span key={t} className="h-2.5 w-8 rounded-sm" style={{ background: scaleColor(t * max, max) }} />)}
            <span>High</span>
          </div>
        </Card>

        <div className="space-y-6">
          <Card title="Lorenz curve" subtitle="Share of complaints vs share of population, wards ordered by reporting rate">
            <ResponsiveContainer width="100%" height={230}>
              <LineChart data={lorenz} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="pop" type="number" domain={[0, 100]} unit="%" tick={{ fontSize: 10, fill: '#64748B' }} />
                <YAxis domain={[0, 100]} unit="%" tick={{ fontSize: 10, fill: '#64748B' }} />
                <Tooltip contentStyle={{ borderRadius: 12, fontSize: 12 }} labelFormatter={(v) => `${v}% of population`} />
                <Legend iconType="plainline" wrapperStyle={{ fontSize: 11 }} />
                <Line dataKey="equal" name="Perfect equality" stroke="#94A3B8" strokeDasharray="4 4" dot={false} />
                <Line dataKey="share" name="Actual" stroke="#2F6DB5" strokeWidth={2.5} dot={{ r: 2 }} />
              </LineChart>
            </ResponsiveContainer>
            <p className="text-xs text-slate-500">The further the curve sags below the diagonal, the more unequal the reporting. Gini = {summary.giniPer1000}.</p>
          </Card>
        </div>
      </div>

      <Card title="Possible blind spots" subtitle="Low complaint rates may mean fewer problems, or residents who report less. Field checks recommended.">
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {blind.map((w) => (
            <div key={w.ward} className="rounded-xl border border-amber-200 bg-amber-50/60 p-4">
              <p className="flex items-center gap-2 font-semibold text-navy-900"><EyeOff className="h-4 w-4 text-amber-600" />{wardLabel(w.ward, w.wardName)}</p>
              <p className="mt-1 text-xs text-slate-600">{w.flagReason}</p>
              <div className="mt-3 grid grid-cols-3 gap-2 text-center text-xs">
                <div className="rounded-lg bg-white p-2"><p className="font-bold text-navy-900">{w.per1000}</p><p className="text-slate-500">per 1,000</p></div>
                <div className="rounded-lg bg-white p-2"><p className="font-bold text-navy-900">{fmtNum(w.density)}</p><p className="text-slate-500">people/km²</p></div>
                <div className="rounded-lg bg-white p-2"><p className="font-bold text-navy-900">{w.drainageCoveragePct}%</p><p className="text-slate-500">drainage</p></div>
              </div>
              <p className="mt-2 text-[10px] text-slate-400">Source: {w.source} ({w.sourceDate}) · Missing data: {w.missingness}</p>
            </div>
          ))}
        </div>
      </Card>

      <Card title="All wards" bodyClass="p-0">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-xs text-slate-500">
              <tr><th className="py-3 pl-5 text-left">Ward</th><th className="px-3 py-3 text-right">Population</th><th className="px-3 py-3 text-right">Density</th><th className="px-3 py-3 text-right">Per 1,000</th><th className="px-3 py-3 text-right">Median fix</th><th className="px-3 py-3 text-right">Overdue</th><th className="px-3 py-3 text-right">Repeats</th><th className="px-3 py-3 pr-5 text-left">Notes</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {[...wards].sort((a, b) => a.ward - b.ward).map((w) => (
                <tr key={w.ward} className={w.blindSpot ? 'bg-amber-50/40' : ''}>
                  <td className="py-2.5 pl-5 font-medium text-navy-900">{w.ward} · {w.wardName}</td>
                  <td className="px-3 py-2.5 text-right tabular-nums">{fmtNum(w.population)}</td>
                  <td className="px-3 py-2.5 text-right tabular-nums">{fmtNum(w.density)}</td>
                  <td className="px-3 py-2.5 text-right tabular-nums">{w.per1000}</td>
                  <td className="px-3 py-2.5 text-right tabular-nums">{fmtHours(w.medianResolutionHours)}</td>
                  <td className="px-3 py-2.5 text-right tabular-nums">{w.overduePct}%</td>
                  <td className="px-3 py-2.5 text-right tabular-nums">{w.recurrences}</td>
                  <td className="px-3 py-2.5 pr-5">{w.blindSpot ? <Badge tone="medium">Possible blind spot</Badge> : w.missingness !== 'None' ? <span className="text-xs text-slate-400">{w.missingness}</span> : null}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="flex items-center gap-1.5 border-t border-slate-100 px-5 py-3 text-xs text-slate-500"><Info className="h-3.5 w-3.5" />Population: estimated from Census 2011 (wards are drawn with about equal population). Context layers: OpenStreetMap.</p>
      </Card>
    </div>
  )
}

function GiniCard({ label, value }) {
  const level = value < 0.2 ? ['Fairly even', 'text-emerald-600'] : value < 0.35 ? ['Moderate inequality', 'text-amber-600'] : ['High inequality', 'text-rose-600']
  return (
    <div className="card p-4">
      <p className="text-xs text-slate-500">{label}</p>
      <p className="text-2xl font-bold text-navy-900">{value.toFixed(3)}</p>
      <div className="mt-2 h-2 rounded-full bg-gradient-to-r from-emerald-400 via-amber-400 to-rose-500"><div className="relative h-2" style={{ width: `${Math.min(100, value * 200)}%` }}><span className="absolute -right-1 -top-1 h-4 w-2 rounded bg-navy-900" /></div></div>
      <p className={`mt-1.5 text-[11px] font-semibold ${level[1]}`}>{level[0]} (0 = equal, 1 = unequal)</p>
    </div>
  )
}
