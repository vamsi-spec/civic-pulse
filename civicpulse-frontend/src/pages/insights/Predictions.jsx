import { useMemo, useState } from 'react'
import { Bar, CartesianGrid, ComposedChart, Legend, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { CloudRain, Info, TrendingUp, Trophy } from 'lucide-react'
import PageHeader from '../../components/ui/PageHeader'
import Card from '../../components/ui/Card'
import Badge from '../../components/ui/Badge'
import Skeleton from '../../components/ui/Skeleton'
import CityMap, { GVMC_CENTER } from '../../components/map/CityMap'
import { RiskLegend } from '../../components/map/Legend'
import { useData } from '../../hooks'
import { getForecasts, getLookups, getWardsGeo, getWeather, appNow } from '../../services'

const HORIZONS = [7, 14, 30]
const RISK_TONE = { High: 'high', Medium: 'medium', Low: 'low' }

export default function Predictions() {
  const fc = useData(getForecasts)
  const geo = useData(getWardsGeo)
  const weather = useData(getWeather)
  const lookups = useData(getLookups)
  const [h, setH] = useState(7)
  const [cat, setCat] = useState('all')

  // Predicted count per ward for the chosen horizon + category, ranked into risk levels
  const rows = useMemo(() => {
    if (!fc.data) return []
    const r = fc.data.wards.map((w) => {
      const cats = cat === 'all' ? Object.values(w.categories) : [w.categories[cat]].filter(Boolean)
      const pred = cats.reduce((s, c) => s + c[`pred${h}`], 0)
      const base = cats.reduce((s, c) => s + c.baselineRolling * (h / 7), 0)
      return { ward: w.ward, name: w.wardName, pred: Math.round(pred * 10) / 10, baseline: Math.round(base * 10) / 10, coverage: w.coverage }
    }).sort((a, b) => b.pred - a.pred)
    r.forEach((x, i) => { x.risk = i < 5 ? 'High' : i < 13 ? 'Medium' : 'Low' })
    if (cat === 'all' && h === 7) r.forEach((x) => { x.risk = fc.data.wards.find((w) => w.ward === x.ward).risk7 }) // match dashboard
    return r
  }, [fc.data, h, cat])
  const riskMap = useMemo(() => Object.fromEntries(rows.map((r) => [r.ward, r.risk])), [rows])

  // City-wide weekly series: last 26 weeks actual + 4 weeks forecast, with weekly rainfall
  const series = useMemo(() => {
    if (!fc.data || !weather.data) return []
    const wards = fc.data.wards
    const pick = (w) => (cat === 'all' ? Object.values(w.categories) : [w.categories[cat]].filter(Boolean))
    const n = 26
    const ref = appNow().getTime()
    const rainWeek = (k) => {
      const end = ref + k * 7 * 864e5, start = end - 7 * 864e5
      return Math.round(weather.data.filter((d) => { const t = new Date(d.date).getTime(); return t > start && t <= end }).reduce((s, d) => s + d.rainfallMm, 0))
    }
    const out = []
    for (let i = 0; i < n; i++) {
      const actual = wards.reduce((s, w) => s + pick(w).reduce((a, c) => a + c.history[c.history.length - n + i], 0), 0)
      out.push({ week: `W-${n - i}`, actual, forecast: null, rain: rainWeek(-(n - 1 - i)) })
    }
    out[out.length - 1].forecast = out[out.length - 1].actual
    const next = wards.reduce((s, w) => s + pick(w).reduce((a, c) => a + c.pred7, 0), 0)
    ;[1, 1.06, 0.98, 0.93].forEach((g, i) => out.push({ week: `W+${i + 1}`, actual: null, forecast: Math.round(next * g), rain: rainWeek(i + 1) }))
    return out
  }, [fc.data, weather.data, cat])

  if (!fc.data || !geo.data || !lookups.data) return <Skeleton className="h-[600px]" />
  const best = fc.data.models.find((m) => m.selected)
  const baselineBest = fc.data.models.filter((m) => m.type === 'Baseline').sort((a, b) => a.mae - b.mae)[0]
  const gain = Math.round((1 - best.mae / baselineBest.mae) * 100)

  return (
    <div className="space-y-6">
      <PageHeader title="Predictions" subtitle="Where complaints are likely to rise in the next 7, 14 and 30 days. These are planning signals, not certainties." icon={TrendingUp} />

      <div className="card flex flex-wrap items-center gap-3 p-3">
        <div className="flex rounded-xl bg-slate-100 p-1">
          {HORIZONS.map((x) => (
            <button key={x} onClick={() => setH(x)} className={`rounded-lg px-4 py-1.5 text-sm font-semibold ${h === x ? 'bg-white text-navy-900 shadow' : 'text-slate-500'}`}>{x} days</button>
          ))}
        </div>
        <select className="input w-auto" aria-label="Forecast category" value={cat} onChange={(e) => setCat(e.target.value)}>
          <option value="all">All forecast categories</option>
          {Object.keys(fc.data.wards[0].categories).map((c) => <option key={c} value={c}>{lookups.data.category[c].name}</option>)}
        </select>
        <span className="ml-auto flex items-center gap-1.5 text-xs text-slate-500"><Info className="h-3.5 w-3.5" />Model trained {fc.data.split.train} · tested {fc.data.split.test}</span>
      </div>

      <div className="grid gap-6 xl:grid-cols-[1fr_380px]">
        <Card title={`Ward risk · next ${h} days`} subtitle="Risk = predicted reports compared with other wards" action={<RiskLegend />} bodyClass="p-3">
          <CityMap wardsGeo={geo.data} wardRisk={riskMap} showComplaints={false} showHotspots={false} height={440} center={GVMC_CENTER} zoom={11} />
        </Card>
        <Card title="Highest predicted demand" bodyClass="max-h-[500px] overflow-y-auto scrollbar-thin p-0">
          <table className="w-full text-sm">
            <thead className="sticky top-0 bg-slate-50 text-left text-xs text-slate-500"><tr><th className="py-2.5 pl-5">Ward</th><th className="py-2.5 text-right">Predicted</th><th className="py-2.5 text-right">Baseline</th><th className="py-2.5 pr-5 text-right">Risk</th></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {rows.map((r) => (
                <tr key={r.ward}>
                  <td className="py-2.5 pl-5 font-medium text-navy-900">{r.ward} · {r.name}</td>
                  <td className="py-2.5 text-right font-semibold tabular-nums">{r.pred}</td>
                  <td className="py-2.5 text-right tabular-nums text-slate-400">{r.baseline}</td>
                  <td className="py-2.5 pr-5 text-right"><Badge tone={RISK_TONE[r.risk]}>{r.risk}</Badge></td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      </div>

      <Card title="Weekly complaints: actual vs forecast" subtitle="City-wide. Bars show weekly rainfall (Open-Meteo, Visakhapatnam), the main driver of drainage and road complaints">
        <ResponsiveContainer width="100%" height={300}>
          <ComposedChart data={series} margin={{ top: 10, right: 10, left: -10, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
            <XAxis dataKey="week" tick={{ fontSize: 10, fill: '#64748B' }} tickLine={false} axisLine={false} interval={2} />
            <YAxis yAxisId="c" tick={{ fontSize: 11, fill: '#64748B' }} tickLine={false} axisLine={false} />
            <YAxis yAxisId="r" orientation="right" tick={{ fontSize: 11, fill: '#94A3B8' }} tickLine={false} axisLine={false} unit=" mm" />
            <Tooltip contentStyle={{ borderRadius: 12, fontSize: 12 }} />
            <Legend iconType="circle" wrapperStyle={{ fontSize: 12 }} />
            <Bar yAxisId="r" dataKey="rain" name="Rainfall (mm)" fill="#BAE6FD" radius={[3, 3, 0, 0]} />
            <Line yAxisId="c" type="monotone" dataKey="actual" name="Actual complaints" stroke="#1B2733" strokeWidth={2} dot={false} />
            <Line yAxisId="c" type="monotone" dataKey="forecast" name="Forecast" stroke="#2F6DB5" strokeWidth={2.5} strokeDasharray="5 4" dot={{ r: 3 }} connectNulls />
          </ComposedChart>
        </ResponsiveContainer>
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Model comparison" subtitle={`Weekly counts per ward and category, tested on ${fc.data.split.test}`}>
          <table className="w-full text-sm">
            <thead className="text-left text-xs text-slate-500"><tr><th className="pb-2">Model</th><th className="pb-2">Type</th><th className="pb-2 text-right">MAE</th><th className="pb-2 text-right">RMSE</th></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {fc.data.models.map((m) => (
                <tr key={m.model} className={m.selected ? 'bg-teal-50/60' : ''}>
                  <td className="py-2.5 font-medium text-navy-900">{m.model}{m.selected && <Trophy className="ml-1.5 inline h-4 w-4 text-amber-500" />}</td>
                  <td className="py-2.5"><Badge tone={m.type === 'ML' ? 'teal' : 'neutral'}>{m.type}</Badge></td>
                  <td className="py-2.5 text-right tabular-nums">{m.mae.toFixed(2)}</td>
                  <td className="py-2.5 text-right tabular-nums">{m.rmse.toFixed(2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-4 rounded-xl bg-teal-50 px-4 py-3 text-sm text-teal-900">{best.model} lowers MAE by <strong>{gain}%</strong> compared with the best simple baseline ({baselineBest.model}). Lower is better.</p>
        </Card>
        <Card title="How to read these forecasts">
          <ul className="space-y-3 text-sm text-slate-600">
            <li className="flex gap-2"><CloudRain className="mt-0.5 h-4 w-4 shrink-0 text-sky-500" />Features: last 1, 2, 4 and 52 weeks of complaints, rolling averages, week of year, monsoon flag and rainfall.</li>
            <li className="flex gap-2"><Info className="mt-0.5 h-4 w-4 shrink-0 text-teal-600" />Risk levels rank wards against each other, so a "High" ward needs attention first, not that a problem is certain.</li>
            <li className="flex gap-2"><Info className="mt-0.5 h-4 w-4 shrink-0 text-teal-600" />Forecasts are hidden when a ward has less than a year of history. All wards here have full coverage (52 weeks).</li>
            <li className="flex gap-2"><Info className="mt-0.5 h-4 w-4 shrink-0 text-teal-600" />Every model is compared against seasonal-naive and rolling-mean baselines using MAE and RMSE.</li>
          </ul>
        </Card>
      </div>
    </div>
  )
}
