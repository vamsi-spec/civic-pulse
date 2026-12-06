import { useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { Clock, ExternalLink, Flame, Layers, Map as MapIcon, MapPin, ShieldAlert, User, X } from 'lucide-react'
import PageHeader from '../../components/ui/PageHeader'
import Badge from '../../components/ui/Badge'
import Skeleton from '../../components/ui/Skeleton'
import CityMap from '../../components/map/CityMap'
import { CategoryLegend } from '../../components/map/Legend'
import PhotoCredit from '../../components/ui/PhotoCredit'
import { useData } from '../../hooks'
import { useFilters } from '../../context/FilterContext'
import { getByWard, getComplaint, getComplaints, getHotspots, getLookups, getMapClusters, getWardsGeo, isLive } from '../../services'
import { fmtDateTime, priorityTone, statusTone, timeAgo } from '../../utils/format'

const Toggle = ({ on, onClick, icon: Icon, children }) => (
  <button onClick={onClick} className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold ring-1 ring-inset transition ${on ? 'bg-navy-900 text-white ring-navy-900' : 'bg-white text-slate-600 ring-slate-200 hover:bg-slate-50'}`}>
    <Icon className="h-3.5 w-3.5" />{children}
  </button>
)

export default function MapView() {
  const { ward, days } = useFilters()
  const [local, setLocal] = useState({ category: 'all', status: 'open', priority: 'all', department: 'all' })
  const [layers, setLayers] = useState({ complaints: true, density: true, hotspots: true })
  const [selected, setSelected] = useState(null)

  const lookups = useData(getLookups)
  const geo = useData(getWardsGeo)
  const hotspots = useData(getHotspots)
  // Live (phase P6): the server sends clusters or points for the part of the city in view. Demo: the whole small list.
  const [view, setView] = useState(null)
  const timer = useRef(null)
  const onViewChange = (v) => { clearTimeout(timer.current); timer.current = setTimeout(() => setView(v), 250) }
  const viewKey = view ? `${view.zoom}:${view.bbox.map((x) => x.toFixed(3)).join(',')}` : ''
  const filterDeps = [ward, days, local.category, local.status, local.priority, local.department]
  const list = useData(() => (isLive ? Promise.resolve([]) : getComplaints({ ward, days, ...local })), filterDeps)
  const mapData = useData(() => (isLive && view ? getMapClusters({ ward, days, ...local }, view) : Promise.resolve(null)), [...filterDeps, viewKey])
  const points = useMemo(() => (mapData.data?.mode === 'points'
    ? mapData.data.items.map(([id, lat, lng, category, status, priority, w, safety]) => ({ id, lat, lng, category, status, priority, ward: w, safety, partial: true }))
    : []), [mapData.data])
  const pick = async (c) => setSelected(c.partial ? await getComplaint(c.id) : c)
  const byWard = useData(() => getByWard({ days, category: local.category }), [days, local.category])

  const colors = useMemo(() => Object.fromEntries((lookups.data?.categories ?? []).map((c) => [c.id, c.color])), [lookups.data])
  const wardValues = useMemo(() => byWard.data && Object.fromEntries(byWard.data.map((w) => [w.ward, w.count])), [byWard.data])
  const shown = isLive ? points : (list.data ?? []).filter((c) => c.status !== 'Merged')
  const set = (k) => (e) => setLocal((s) => ({ ...s, [k]: e.target.value }))
  const flip = (k) => () => setLayers((s) => ({ ...s, [k]: !s[k] }))

  return (
    <div>
      <PageHeader title="Complaint Map" subtitle="Every complaint on the map, with ward density and DBSCAN hotspots" icon={MapIcon} />

      <div className="card mb-4 flex flex-wrap items-center gap-3 p-3">
        <select className="input w-auto py-2" aria-label="Category" value={local.category} onChange={set('category')}>
          <option value="all">All categories</option>
          {lookups.data?.categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select>
        <select className="input w-auto py-2" aria-label="Status" value={local.status} onChange={set('status')}>
          <option value="all">All statuses</option><option value="open">Open only</option><option value="closed">Resolved / closed</option>
        </select>
        <select className="input w-auto py-2" aria-label="Priority" value={local.priority} onChange={set('priority')}>
          <option value="all">All priorities</option><option>High</option><option>Medium</option><option>Low</option>
        </select>
        <select className="input w-auto py-2" aria-label="Department" value={local.department} onChange={set('department')}>
          <option value="all">All departments</option>
          {lookups.data?.departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
        </select>
        <div className="ml-auto flex flex-wrap gap-2">
          <Toggle on={layers.complaints} onClick={flip('complaints')} icon={MapPin}>Complaints</Toggle>
          <Toggle on={layers.density} onClick={flip('density')} icon={Layers}>Ward density</Toggle>
          <Toggle on={layers.hotspots} onClick={flip('hotspots')} icon={Flame}>Hotspots</Toggle>
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-[1fr_340px]">
        <div className="card p-2">
          {geo.data && lookups.data && wardValues ? (
            <CityMap
              wardsGeo={geo.data}
              wardValues={layers.density ? wardValues : undefined}
              complaints={shown}
              hotspots={hotspots.data?.hotspots ?? []}
              categoryColor={colors}
              showComplaints={layers.complaints}
              showHotspots={layers.hotspots}
              selectedWard={ward}
              selectedComplaintId={selected?.id}
              onComplaintClick={pick}
              clusters={isLive && mapData.data?.mode === 'clusters' ? mapData.data.items : undefined}
              onViewChange={isLive ? onViewChange : undefined}
              height="calc(100vh - 290px)"
            />
          ) : <Skeleton className="h-[560px]" />}
          <div className="flex flex-wrap items-center justify-between gap-3 px-3 py-3">
            {lookups.data && <CategoryLegend categories={lookups.data.categories} />}
            <span className="text-xs font-semibold text-navy-900" aria-live="polite">{isLive ? (mapData.data ? `${mapData.data.count.toLocaleString('en-IN')} complaints in view${mapData.data.mode === 'clusters' ? ' (grouped; zoom in for each one)' : ''}` : 'Loading…') : list.loading ? 'Loading…' : `${shown.length.toLocaleString('en-IN')} complaints shown`}</span>
          </div>
        </div>

        <aside className="card h-fit p-5">
          {!selected ? (
            <div className="py-10 text-center">
              <div className="mx-auto grid h-12 w-12 place-items-center rounded-2xl bg-teal-50 text-teal-700"><MapPin className="h-5 w-5" /></div>
              <p className="mt-3 font-semibold text-navy-900">Select a complaint</p>
              <p className="mt-1 text-sm text-slate-500">Click any dot on the map to see its details here.</p>
              <div className="mt-6 space-y-2 text-left text-xs text-slate-500">
                <p><span className="font-semibold text-navy-900">Ward density:</span> darker = more complaints in the selected period.</p>
                <p><span className="font-semibold text-navy-900">Hotspots:</span> dashed red circles found by DBSCAN clustering (eps 150 m, min 5).</p>
              </div>
            </div>
          ) : (
            <ComplaintSummary c={selected} lookups={lookups.data} onClose={() => setSelected(null)} />
          )}
        </aside>
      </div>
    </div>
  )
}

function ComplaintSummary({ c, lookups, onClose }) {
  const cat = lookups.category[c.category]
  return (
    <div>
      <div className="flex items-start justify-between">
        <div>
          <p className="font-mono text-xs text-slate-500">{c.id}</p>
          <h3 className="mt-0.5 font-semibold text-navy-900">{cat.name}</h3>
        </div>
        <button onClick={onClose} className="rounded-lg p-1 text-slate-400 hover:bg-slate-100" aria-label="Close"><X className="h-4 w-4" /></button>
      </div>
      <div className="mt-2 flex flex-wrap gap-1.5">
        <Badge tone={statusTone(c.status)}>{c.status}</Badge>
        <Badge tone={priorityTone(c.priority)}>{c.priority} · {c.priorityScore}</Badge>
        {c.overdue && <Badge tone="overdue">Overdue</Badge>}
        {c.safety && <Badge tone="safety"><ShieldAlert className="h-3 w-3" />Safety</Badge>}
      </div>
      <img src={c.photo} alt={`${cat.name} photo`} className="mt-4 aspect-[4/3] w-full rounded-xl object-cover" />
      <PhotoCredit credit={c.photoCredit} className="mt-1" />
      <p className="mt-3 text-sm text-slate-700">“{c.description}”</p>
      <dl className="mt-4 space-y-2 text-xs">
        <div className="flex gap-2"><MapPin className="h-3.5 w-3.5 shrink-0 text-slate-400" /><span>{c.address}</span></div>
        <div className="flex gap-2"><Clock className="h-3.5 w-3.5 shrink-0 text-slate-400" /><span>Reported {timeAgo(c.createdAt)} · due {fmtDateTime(c.dueAt)}</span></div>
        <div className="flex gap-2"><User className="h-3.5 w-3.5 shrink-0 text-slate-400" /><span>{c.assignedTo ? `Assigned to ${c.assignedTo}` : 'Not yet assigned'} · {lookups.department[c.department].name}</span></div>
      </dl>
      {c.reportCount > 1 && <p className="mt-3 rounded-lg bg-violet-50 px-3 py-2 text-xs text-violet-700">Part of a group of {c.reportCount} related reports</p>}
      <Link to={`/app/complaints/${c.id}`} className="btn-primary mt-5 w-full py-2.5">View full details <ExternalLink className="h-4 w-4" /></Link>
    </div>
  )
}
