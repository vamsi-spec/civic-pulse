import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, CheckCircle2, ClipboardList, Clock, Download, Layers, ShieldAlert, TriangleAlert, LayoutDashboard } from 'lucide-react'
import PageHeader from '../../components/ui/PageHeader'
import StatCard from '../../components/ui/StatCard'
import Card from '../../components/ui/Card'
import Badge from '../../components/ui/Badge'
import Skeleton from '../../components/ui/Skeleton'
import CityMap from '../../components/map/CityMap'
import { RiskLegend } from '../../components/map/Legend'
import { DonutChart, ForecastChart, HBarList, TrendChart } from '../../components/charts/Charts'
import { useData } from '../../hooks'
import { useFilters, DATE_RANGES } from '../../context/FilterContext'
import {
  getByCategory, getByWard, getForecasts, getHotspots, getKpis, getLookups, getMonthlyTrend,
  getRecommendedActions, getWardForecast, getWardsGeo,
} from '../../services'
import { fmtNum, fmtHours, wardLabel } from '../../utils/format'

const PRIORITY_TONE = { Critical: 'safety', High: 'high', Medium: 'medium', Low: 'low' }

export default function Dashboard() {
  const { ward, days } = useFilters()
  const f = { ward, days }
  const rangeLabel = DATE_RANGES.find((r) => r.days === days)?.label.toLowerCase()

  const kpis = useData(() => getKpis(f), [ward, days])
  const geo = useData(getWardsGeo)
  const byWard = useData(() => getByWard({ days }), [days])
  const hotspots = useData(getHotspots)
  const forecasts = useData(getForecasts)
  const lookups = useData(getLookups)
  const byCat = useData(() => getByCategory(f), [ward, days])
  const trend = useData(() => getMonthlyTrend({ ward }), [ward])
  const actions = useData(() => getRecommendedActions({ ward }), [ward])

  const [panelWard, setPanelWard] = useState(null)
  const highestRiskWard = forecasts.data?.wards.slice().sort((a, b) => b.total7 - a.total7)[0]?.ward
  const activeWard = panelWard ?? (ward !== 'all' ? Number(ward) : highestRiskWard)

  const wardValues = useMemo(() => byWard.data && Object.fromEntries(byWard.data.map((w) => [w.ward, w.count])), [byWard.data])
  const k = kpis.data

  return (
    <div className="space-y-6">
      <PageHeader
        title="Municipal Dashboard"
        subtitle={`Greater Visakhapatnam, ${ward === 'all' ? 'all wards' : `ward ${ward}`}, ${rangeLabel}`}
        icon={LayoutDashboard}
        actions={<><button className="btn-outline py-2" onClick={() => window.print()}><Download className="h-4 w-4" />Export</button></>}
      />

      {/* KPI row */}
      {!k ? (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">{[...Array(5)].map((_, i) => <Skeleton key={i} className="h-[88px]" />)}</div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
          <StatCard label="Total Reports" value={fmtNum(k.total)} icon={ClipboardList} tone="navy" hint={rangeLabel} />
          <StatCard label="Open Complaints" value={fmtNum(k.open)} icon={Clock} tone="amber" hint={`${fmtNum(k.overdueOpen)} overdue`} />
          <StatCard label="Resolved" value={fmtNum(k.resolved)} icon={CheckCircle2} tone="green" hint={`median ${fmtHours(k.medianResolutionHours)}`} />
          <StatCard label="High-Risk Wards" value={k.highRiskWards} icon={TriangleAlert} tone="red" hint="next 7 days (forecast)" />
          <StatCard label="Related Issue Groups" value={fmtNum(k.relatedGroups)} icon={Layers} tone="violet" hint="duplicate reports grouped" />
        </div>
      )}

      {/* Map + ward insight panel */}
      <div className="grid gap-6 xl:grid-cols-3">
        <Card
          className="xl:col-span-2"
          title="Ward-level Complaint Density"
          subtitle="Darker wards had more complaints in this period. Dashed circles are hotspots. Click a ward to see its forecast."
          action={<Link to="/app/map" className="text-sm font-semibold text-teal-700 hover:underline">Full map</Link>}
          bodyClass="p-3"
        >
          {geo.data && wardValues ? (
            <CityMap
              wardsGeo={geo.data}
              wardValues={wardValues}
              hotspots={hotspots.data?.hotspots ?? []}
              showComplaints={false}
              selectedWard={activeWard}
              onWardClick={setPanelWard}
              height={430}
            />
          ) : <Skeleton className="h-[430px]" />}
        </Card>

        <WardPanel wardId={activeWard} wards={geo.data} onChange={setPanelWard} lookups={lookups.data} model={forecasts.data?.modelByHorizon?.['7']} />
      </div>

      {/* Recommended actions + category mix */}
      <div className="grid gap-6 xl:grid-cols-3">
        <Card className="xl:col-span-2" title="Recommended Actions" subtitle="Suggestions from forecasts, hotspots, safety alerts and repeat complaints, for an officer to review" bodyClass="p-0">
          {!actions.data || !lookups.data ? <div className="p-5"><Skeleton className="h-60" /></div> : actions.data.length === 0 ? (
            <p className="p-6 text-sm text-slate-500">No actions for this ward right now.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-slate-50 text-left text-xs text-slate-500">
                  <tr><th className="px-5 py-3">Priority</th><th className="px-3 py-3">Ward</th><th className="px-3 py-3">Issue</th><th className="px-3 py-3">Recommended action</th><th className="px-5 py-3">Why</th></tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {actions.data.slice(0, 8).map((a, i) => (
                    <tr key={i} className="hover:bg-slate-50/60">
                      <td className="px-5 py-3"><Badge tone={PRIORITY_TONE[a.priority]}>{a.priority}</Badge></td>
                      <td className="px-3 py-3 whitespace-nowrap font-medium text-navy-900">{a.ward} · {a.wardName}</td>
                      <td className="px-3 py-3 whitespace-nowrap">{lookups.data.category[a.category]?.name}</td>
                      <td className="px-3 py-3">{a.action}<span className="ml-2 text-[11px] text-slate-400">({a.type})</span></td>
                      <td className="px-5 py-3 text-xs text-slate-500">{a.reason}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        <Card title="Complaints by Category" subtitle={rangeLabel}>
          {byCat.data ? (
            <>
              <DonutChart data={byCat.data.filter((d) => d.count > 0)} />
              <div className="mt-3 grid grid-cols-2 gap-x-3 gap-y-1.5">
                {byCat.data.slice(0, 8).map((c) => (
                  <span key={c.id} className="flex items-center justify-between gap-2 text-xs">
                    <span className="flex items-center gap-1.5 truncate text-slate-600"><span className="h-2 w-2 shrink-0 rounded-full" style={{ background: c.color }} />{c.name}</span>
                    <span className="font-semibold text-navy-900">{c.count}</span>
                  </span>
                ))}
              </div>
            </>
          ) : <Skeleton className="h-72" />}
        </Card>
      </div>

      {/* Trend */}
      <Card title="Complaint Trend · last 12 months" subtitle="Monsoon months (Jun–Oct) bring a clear rise in drainage, waterlogging and road complaints">
        {trend.data ? <TrendChart data={trend.data} height={280} /> : <Skeleton className="h-[280px]" />}
      </Card>

      {k && k.safetyOpen > 0 && (
        <Link to="/app/alerts" className="flex items-center justify-between rounded-2xl bg-rose-50 px-5 py-4 text-rose-800 ring-1 ring-rose-200 hover:bg-rose-100">
          <span className="flex items-center gap-3 text-sm font-semibold"><ShieldAlert className="h-5 w-5" />{k.safetyOpen} open public-safety hazards need urgent attention</span>
          <ArrowRight className="h-4 w-4" />
        </Link>
      )}
    </div>
  )
}

function WardPanel({ wardId, wards, onChange, lookups, model }) {
  const { data, loading } = useData(() => getWardForecast(wardId), [wardId])
  const list = wards?.features.map((f) => f.properties) ?? []
  return (
    <Card title="Ward Risk & Insights" subtitle="Forecast signals, not certainties" action={<RiskLegend />}>
      <select className="input" aria-label="Ward" value={wardId ?? ''} onChange={(e) => onChange(Number(e.target.value))}>
        {list.map((w) => <option key={w.id} value={w.id}>{wardLabel(w.number, w.name)}</option>)}
      </select>
      {loading || !data || !lookups ? <Skeleton className="mt-4 h-80" /> : (
        <div className="mt-4 space-y-5">
          <div className="grid grid-cols-2 gap-3">
            {[['7-day risk', data.ward.risk7], ['30-day risk', data.ward.risk30]].map(([l, r]) => (
              <div key={l} className="rounded-xl border border-slate-100 p-3">
                <p className="text-xs text-slate-500">{l}</p>
                <Badge tone={r === 'High' ? 'high' : r === 'Medium' ? 'medium' : 'low'} className="mt-1 text-sm">{r}</Badge>
              </div>
            ))}
          </div>
          <div>
            <p className="mb-2 text-xs font-semibold text-slate-500">Top issues · last 90 days</p>
            <HBarList items={data.topIssues.slice(0, 4).map((t) => ({ label: lookups.category[t.id].name, value: t.recent, color: lookups.category[t.id].color }))} />
          </div>
          <div>
            <p className="mb-1 text-xs font-semibold text-slate-500">Weekly complaints · actual vs forecast</p>
            <ForecastChart data={data.series} />
            <p className="mt-1 text-[11px] text-slate-400">Model: {model ?? 'XGBoost'} · expected {data.ward.total7} reports next week · {data.ward.coverage}</p>
          </div>
        </div>
      )}
    </Card>
  )
}
