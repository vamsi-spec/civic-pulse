import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { Rectangle, Tooltip } from 'react-leaflet'
import { Flame, Grid3x3, Target, TrendingDown, TrendingUp } from 'lucide-react'
import PageHeader from '../../components/ui/PageHeader'
import Card from '../../components/ui/Card'
import Badge from '../../components/ui/Badge'
import Skeleton from '../../components/ui/Skeleton'
import CityMap from '../../components/map/CityMap'
import { useData } from '../../hooks'
import { getComplaintIndex, getHotspots, getLookups, getWardsGeo } from '../../services'
import { fmtDate } from '../../utils/format'

const HALF_LAT = 0.001125, HALF_LNG = 0.00118 // half of a 250 m grid cell

export default function Hotspots() {
  const hs = useData(getHotspots)
  const geo = useData(getWardsGeo)
  const lookups = useData(getLookups)
  const index = useData(getComplaintIndex)
  const [selected, setSelected] = useState(null)
  const [showGrid, setShowGrid] = useState(false)

  const members = useMemo(() => {
    if (!selected || !index.data) return []
    return selected.memberIds.map((id) => index.data[id]).filter(Boolean)
  }, [selected, index.data])
  const colors = useMemo(() => Object.fromEntries((lookups.data?.categories ?? []).map((c) => [c.id, c.color])), [lookups.data])

  if (!hs.data || !geo.data || !lookups.data) return <Skeleton className="h-[600px]" />
  const { hotspots, gridBaseline, metrics } = hs.data

  return (
    <div className="space-y-6">
      <PageHeader title="Hotspots" subtitle="Dense clusters of complaints found with DBSCAN (eps 150 m, min 5 points), compared with a simple 250 m grid" icon={Flame} />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <MetricCard icon={Target} label="DBSCAN clusters" value={metrics.dbscan.clusters} hint={`${metrics.dbscan.noisePct}% of points are noise`} />
        <MetricCard icon={Target} label="Silhouette score" value={metrics.dbscan.silhouette} hint="cluster separation (−1 to 1, higher is better)" />
        <MetricCard icon={Flame} label="Known hotspots found (DBSCAN)" value={metrics.dbscan.plantedRecovered} hint="against known hotspots" tone="teal" />
        <MetricCard icon={Grid3x3} label="Known hotspots found (grid)" value={metrics.grid.plantedRecovered} hint={`${metrics.grid.cells} busy ${metrics.grid.cellSizeM} m cells (baseline)`} tone="amber" />
      </div>

      <div className="grid gap-6 xl:grid-cols-[1fr_380px]">
        <Card
          title={selected ? `${selected.id} · ${selected.wardName}` : 'Hotspot map'}
          subtitle={selected ? `${members.length} complaints in this cluster (last 6 months)` : 'Click a hotspot in the list to see its complaints'}
          action={<button onClick={() => setShowGrid((g) => !g)} className={`rounded-lg px-3 py-1.5 text-xs font-semibold ring-1 ring-inset ${showGrid ? 'bg-amber-500 text-white ring-amber-500' : 'text-slate-600 ring-slate-200'}`}><Grid3x3 className="mr-1 inline h-3.5 w-3.5" />Grid baseline</button>}
          bodyClass="p-3"
        >
          <CityMap
            key={selected?.id ?? 'all'}
            wardsGeo={geo.data}
            hotspots={selected ? [selected] : hotspots}
            complaints={members}
            categoryColor={colors}
            center={selected?.center}
            zoom={selected ? 16 : 13}
            height={520}
          >
            {showGrid && gridBaseline.map((g, i) => (
              <Rectangle key={i} bounds={[[g.lat - HALF_LAT, g.lng - HALF_LNG], [g.lat + HALF_LAT, g.lng + HALF_LNG]]} pathOptions={{ color: '#D97706', weight: 1.5, fillColor: '#F59E0B', fillOpacity: Math.min(0.6, g.count / 30) }}>
                <Tooltip>Grid cell · {g.count} complaints (90 days)</Tooltip>
              </Rectangle>
            ))}
          </CityMap>
          {selected && <button className="btn-ghost mt-2 text-sm" onClick={() => setSelected(null)}>← Show all hotspots</button>}
        </Card>

        <Card title={`${hotspots.length} active hotspots`} subtitle="Sorted by size" bodyClass="max-h-[600px] overflow-y-auto scrollbar-thin p-3">
          <ul className="space-y-2">
            {hotspots.map((h) => {
              const cat = lookups.data.category[h.dominantCategory]
              const up = h.trend > 0
              return (
                <li key={h.id}>
                  <button onClick={() => setSelected(h)} className={`w-full rounded-xl border p-3 text-left transition ${selected?.id === h.id ? 'border-teal-500 bg-teal-50' : 'border-slate-100 hover:bg-slate-50'}`}>
                    <div className="flex items-center justify-between">
                      <span className="font-mono text-xs font-semibold text-navy-900">{h.id}</span>
                      <span className={`flex items-center gap-1 text-xs font-semibold ${up ? 'text-rose-600' : 'text-emerald-600'}`}>
                        {up ? <TrendingUp className="h-3.5 w-3.5" /> : <TrendingDown className="h-3.5 w-3.5" />}{up ? '+' : ''}{Math.round(h.trend * 100)}% vs prev. month
                      </span>
                    </div>
                    <p className="mt-1 font-semibold text-navy-900">{h.wardName}</p>
                    <p className="flex items-center gap-1.5 text-xs text-slate-500"><span className="h-2 w-2 rounded-full" style={{ background: cat.color }} />{cat.name} · radius {h.radiusM} m</p>
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      <Badge tone="neutral">{h.count} reports</Badge>
                      <Badge tone="open">{h.openCount} open</Badge>
                      {h.overdueCount > 0 && <Badge tone="overdue">{h.overdueCount} overdue</Badge>}
                    </div>
                    {h.earliestDue && <p className="mt-1.5 text-[11px] text-slate-400">Earliest open deadline {fmtDate(h.earliestDue)}</p>}
                  </button>
                </li>
              )
            })}
          </ul>
        </Card>
      </div>

      {selected && members.length > 0 && (
        <Card title={`Complaints in ${selected.id}`} bodyClass="p-0">
          <div className="max-h-80 overflow-y-auto scrollbar-thin">
            <table className="w-full text-sm">
              <tbody className="divide-y divide-slate-100">
                {members.slice().sort((a, b) => new Date(b.createdAt) - new Date(a.createdAt)).map((c) => (
                  <tr key={c.id} className="hover:bg-slate-50">
                    <td className="px-5 py-2.5 font-mono text-xs"><Link className="text-teal-700 hover:underline" to={`/app/complaints/${c.id}`}>{c.id}</Link></td>
                    <td className="px-3 py-2.5 text-slate-600">{c.description}</td>
                    <td className="px-3 py-2.5 whitespace-nowrap text-xs text-slate-500">{fmtDate(c.createdAt)}</td>
                    <td className="px-5 py-2.5"><Badge tone={c.isOpen ? (c.overdue ? 'overdue' : 'open') : 'resolved'}>{c.status}</Badge></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  )
}

function MetricCard({ icon: Icon, label, value, hint, tone = 'navy' }) {
  const t = { navy: 'bg-navy-50 text-navy-900', teal: 'bg-teal-50 text-teal-700', amber: 'bg-amber-50 text-amber-600' }[tone]
  return (
    <div className="card flex items-start gap-3 p-4">
      <div className={`grid h-10 w-10 shrink-0 place-items-center rounded-xl ${t}`}><Icon className="h-5 w-5" /></div>
      <div><p className="text-xs text-slate-500">{label}</p><p className="text-xl font-bold text-navy-900">{value}</p><p className="text-[11px] text-slate-400">{hint}</p></div>
    </div>
  )
}
