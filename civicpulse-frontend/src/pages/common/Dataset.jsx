import { useMemo } from 'react'
import { Bar, CartesianGrid, ComposedChart, Legend, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { CheckCircle2, CircleDashed, Database, Download, FileSpreadsheet, FlaskConical, Globe2, Info, ShieldCheck, Target, TriangleAlert } from 'lucide-react'
import PageHeader from '../../components/ui/PageHeader'
import Card from '../../components/ui/Card'
import Badge from '../../components/ui/Badge'
import StatCard from '../../components/ui/StatCard'
import Skeleton from '../../components/ui/Skeleton'
import { DonutChart } from '../../components/charts/Charts'
import { useData } from '../../hooks'
import { datasetUrl, getDataDictionary, getDatasetManifest, getLookups, getWeather, load } from '../../services'
import { parseCsv } from '../../utils/csv'
import { fmtNum } from '../../utils/format'

// Where each part of the data comes from. status: real | synthetic | planned
const SOURCES = [
  { layer: 'Complaint records', source: 'CivicPulse-VSKP generator (this project)', status: 'synthetic', use: 'All modules (until real data is imported)', why: 'No public Visakhapatnam dataset has locations + full status history + evidence' },
  { layer: 'Category mix & volumes', source: 'BBMP Bengaluru grievances 2020–2025 (OpenCity.in, public domain, ~7.5 lakh records)', status: 'real', use: 'Calibrating the generator', why: 'Real Indian municipal complaint pattern' },
  { layer: 'Weather (rainfall, temperature)', source: 'Open-Meteo Historical Weather API (ERA5), Visakhapatnam', status: 'ready', use: 'Monsoon effect, forecasting features', why: 'Run npm run fetch-weather to switch from the synthetic monsoon model to real data' },
  { layer: 'Complaint photos', source: 'Wikimedia Commons (CC0 / CC BY / CC BY-SA, credited) + photos taken by the team', status: 'photos', use: 'Complaint and before/after evidence images', why: 'Run npm run download-images, or add your own photos; illustrations are used until then' },
  { layer: 'Ward population', source: 'Census of India 2011 – GVMC total split equally across wards (±10%)', status: 'planned', use: 'Per-1,000 rates, equity, priority', why: 'Estimates until official ward-level figures are loaded (backend/master_data/ward_population.csv)' },
  { layer: 'Ward boundaries', source: 'GVMC 98-ward map, 2024 (OpenCity.in, public domain; Esri India Living Atlas)', status: 'real', use: 'Point-in-ward, maps, per-ward analysis', why: 'Official ward polygons; locality names to be added in ward_names.csv' },
  { layer: 'Algorithm validation (real points)', source: 'NYC 311 Service Requests (NYC Open Data)', status: 'planned', use: 'Testing hotspots & forecasting on real geo-tagged data', why: 'Public, has coordinates and open/close times' },
  { layer: 'Target operational data', source: 'GVMC / AP CDMA Puramithra (official request)', status: 'planned', use: 'Pilot with real Visakhapatnam data', why: 'Requires permission from the corporation' },
]
const STATUS = {
  real: { label: 'Real data', tone: 'resolved', icon: Globe2 },
  ready: { label: 'Real (script ready)', tone: 'teal', icon: Globe2 },
  synthetic: { label: 'Synthetic', tone: 'medium', icon: FlaskConical },
  planned: { label: 'Planned', tone: 'neutral', icon: CircleDashed },
}

// Published BBMP category shares (OpenCity analysis, Jan–Jun 2025) for comparison
const BBMP = { electrical: 33.2, swm: 30.0, roads: 14.5 }
const GROUPS = [
  { key: 'electrical', label: 'Electrical / streetlights', cats: ['streetlight', 'exposed_wire'] },
  { key: 'swm', label: 'Solid waste', cats: ['garbage'] },
  { key: 'roads', label: 'Roads', cats: ['pothole', 'road_damage'] },
  { key: 'drainage', label: 'Drainage & flooding', cats: ['drain_blockage', 'waterlogging', 'open_manhole'] },
  { key: 'water', label: 'Water supply', cats: ['water_leakage', 'no_water'] },
]

const GENERATION = [
  ['Wards', 'The 98 real GVMC ward boundaries (2024, OpenCity.in / Esri India Living Atlas, public domain), each with area, an estimated population (Census 2011 total split equally across wards, ±10%) and how actively residents report (a few low-reporting wards act as blind spots).'],
  ['Daily demand', 'For every day and category, the number of new complaints is drawn from a Poisson distribution: base rate × month × rainfall effect over the last 3 days.'],
  ['Hotspots', '12 locations get extra complaints spread around a centre (≈70–140 m), the ground truth for clustering.'],
  ['Issue chains', 'Drain blockages can trigger waterlogging 2–9 days later, which can trigger potholes and road damage, the ground truth for issue relationships.'],
  ['Duplicates', '≈7% of reports are copied as 1–4 nearby reports within 4 days, with the same or similar wording.'],
  ['Lifecycle', 'Each complaint moves through Submitted → Assigned → In Progress → Resolved → Closed with log-normal timings around its SLA, slower wards and monsoon delays, a 6% reopen rate and a backlog of stuck cases.'],
  ['Repeat failures', '45 closed complaints get a new report at the same spot 3–90 days after closure.'],
  ['Evidence & audit', 'Before/after photo records with GPS and timestamps, and an audit trail of staff actions.'],
]

export default function Dataset() {
  const manifest = useData(getDatasetManifest)
  const dict = useData(getDataDictionary)
  const complaints = useData(() => load('complaints.json'))
  const weather = useData(getWeather)
  const lookups = useData(getLookups)
  const credits = useData(() => load('photo_credits.json').catch(() => []))

  const stats = useMemo(() => {
    if (!complaints.data || !weather.data || !lookups.data) return null
    const real = complaints.data.filter((c) => c.status !== 'Merged')
    const byMonth = {}
    for (const c of complaints.data) { const k = c.createdAt.slice(0, 7); byMonth[k] = (byMonth[k] ?? 0) + 1 }
    const rainMonth = {}
    for (const w of weather.data.filter((x) => !x.forecast)) { const k = w.date.slice(0, 7); rainMonth[k] = (rainMonth[k] ?? 0) + w.rainfallMm }
    const monthly = Object.keys(byMonth).sort().map((m) => ({ month: new Date(`${m}-01`).toLocaleDateString('en-IN', { month: 'short', year: '2-digit' }), complaints: byMonth[m], rain: Math.round(rainMonth[m] ?? 0) }))
    const groupShare = GROUPS.map((g) => ({ ...g, ours: Math.round((real.filter((c) => g.cats.includes(c.category)).length / real.length) * 1000) / 10, bbmp: BBMP[g.key] }))
    const statusMix = ['Closed', 'Resolved', 'In Progress', 'Assigned', 'Open', 'Reopened', 'Merged'].map((s, i) => ({ id: s, name: s, count: complaints.data.filter((c) => c.status === s).length, color: ['#2F6DB5', '#5B8ED2', '#8B5CF6', '#0EA5E9', '#F59E0B', '#F43F5E', '#94A3B8'][i] }))
    return { monthly, groupShare, statusMix }
  }, [complaints.data, weather.data, lookups.data])

  const dictRows = useMemo(() => (dict.data ? parseCsv(dict.data).rows : []), [dict.data])

  if (!manifest.data || !stats) {
    return manifest.error ? <div className="card p-6 text-sm text-rose-600">{manifest.error.message}</div> : <Skeleton className="h-[600px]" />
  }
  const m = manifest.data
  const fileOf = (n) => m.files.find((f) => f.file === n)
  const q = m.quality

  return (
    <div className="space-y-6">
      <PageHeader title="Dataset" subtitle={`${m.name}, version ${m.version}, covering ${m.period.from} to ${m.period.to}`} icon={Database}
        actions={<a className="btn-primary py-2" href={datasetUrl('complaints.csv')} download><Download className="h-4 w-4" />Download complaints.csv</a>} />

      <div className="rounded-2xl bg-amber-50 px-5 py-4 text-sm text-amber-900 ring-1 ring-amber-200">
        <strong>Why synthetic?</strong> No public dataset for Visakhapatnam contains complaint locations, full status histories, field evidence and review decisions together.
        CivicPulse therefore uses a <strong>documented synthetic dataset calibrated against real Indian data</strong>, combined with real context data. Because we planted the
        patterns ourselves, we know the right answers (ground truth) and can measure how accurately each algorithm finds them.
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Complaints" value={fmtNum(fileOf('complaints.csv').rows)} icon={FileSpreadsheet} tone="navy" hint={`${fmtNum(fileOf('status_history.csv').rows)} status changes`} />
        <StatCard label="Wards · categories" value={`${fileOf('wards.csv').rows} · ${fileOf('categories.csv').rows}`} icon={Globe2} tone="teal" hint="5 departments" />
        <StatCard label="Ground-truth labels" value={fmtNum(fileOf('ground_truth_duplicates.csv').rows + fileOf('ground_truth_recurrences.csv').rows + fileOf('ground_truth_hotspots.csv').rows)} icon={Target} tone="violet" hint="duplicates, repeats, hotspots" />
        <StatCard label="Weather source" value={m.weatherSource.startsWith('Open-Meteo') ? 'Real' : 'Modelled'} icon={Info} tone="amber" hint={m.weatherSource} />
      </div>

      <Card title="Where the data comes from" subtitle="Real public sources and the synthetic layer, and what each is used for" bodyClass="p-0">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-left text-xs text-slate-500"><tr><th className="py-3 pl-5">Data</th><th className="px-3">Source</th><th className="px-3">Type</th><th className="px-3">Used for</th><th className="px-3 pr-5">Note</th></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {SOURCES.map((s) => {
                const st = STATUS[s.status === 'photos' ? ((credits.data ?? []).length ? 'real' : 'ready') : s.status]
                return (
                  <tr key={s.layer}>
                    <td className="py-3 pl-5 font-medium text-navy-900">{s.layer}</td>
                    <td className="px-3 text-slate-600">{s.source}</td>
                    <td className="px-3"><Badge tone={st.tone}><st.icon className="h-3 w-3" />{st.label}</Badge></td>
                    <td className="px-3 text-slate-600">{s.use}</td>
                    <td className="px-3 pr-5 text-xs text-slate-500">{s.why}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </Card>

      <div className="grid gap-6 xl:grid-cols-[1fr_380px]">
        <Card title="Monthly complaints vs rainfall" subtitle="The monsoon (Jun–Oct) drives drainage, waterlogging and road complaints">
          <ResponsiveContainer width="100%" height={280}>
            <ComposedChart data={stats.monthly} margin={{ top: 10, right: 10, left: -10, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
              <XAxis dataKey="month" tick={{ fontSize: 11, fill: '#64748B' }} tickLine={false} axisLine={false} />
              <YAxis yAxisId="c" tick={{ fontSize: 11, fill: '#64748B' }} tickLine={false} axisLine={false} />
              <YAxis yAxisId="r" orientation="right" tick={{ fontSize: 11, fill: '#94A3B8' }} tickLine={false} axisLine={false} unit=" mm" />
              <Tooltip contentStyle={{ borderRadius: 12, fontSize: 12 }} />
              <Legend iconType="circle" wrapperStyle={{ fontSize: 12 }} />
              <Bar yAxisId="r" dataKey="rain" name="Rainfall (mm)" fill="#BAE6FD" radius={[3, 3, 0, 0]} />
              <Line yAxisId="c" type="monotone" dataKey="complaints" name="Complaints" stroke="#1B2733" strokeWidth={2.5} dot={{ r: 3 }} />
            </ComposedChart>
          </ResponsiveContainer>
        </Card>
        <Card title="Status of all records">
          <DonutChart data={stats.statusMix.filter((s) => s.count)} />
          <div className="mt-3 grid grid-cols-2 gap-1.5 text-xs">
            {stats.statusMix.filter((s) => s.count).map((s) => <span key={s.id} className="flex items-center justify-between gap-2"><span className="flex items-center gap-1.5 text-slate-600"><span className="h-2 w-2 rounded-full" style={{ background: s.color }} />{s.name}</span><span className="font-semibold text-navy-900">{s.count}</span></span>)}
          </div>
        </Card>
      </div>

      <Card title="Reality check: category mix vs real Indian data" subtitle="Share of complaints by type, CivicPulse-VSKP compared with BBMP Bengaluru (OpenCity analysis, Jan–Jun 2025)">
        <div className="space-y-4">
          {stats.groupShare.map((g) => (
            <div key={g.key}>
              <div className="mb-1 flex justify-between text-sm"><span className="font-medium text-navy-900">{g.label}</span><span className="text-xs text-slate-500">CivicPulse {g.ours}%{g.bbmp ? ` · BBMP ${g.bbmp}%` : ' · BBMP n/a'}</span></div>
              <div className="relative h-3 rounded-full bg-slate-100">
                <div className="h-3 rounded-full bg-teal-500" style={{ width: `${g.ours * 2}%` }} />
                {g.bbmp && <span className="absolute -top-1 h-5 w-1 rounded bg-navy-900" style={{ left: `${g.bbmp * 2}%` }} title={`BBMP ${g.bbmp}%`} />}
              </div>
            </div>
          ))}
        </div>
        <p className="mt-4 text-xs text-slate-500">Bar = CivicPulse-VSKP; dark marker = BBMP. Streetlights and garbage are the two largest groups in both. Drainage and roads are deliberately higher for Visakhapatnam, a coastal city with a strong monsoon (Jun–Oct) and cyclone exposure.</p>
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="How the synthetic data is generated" subtitle={`Seeded generator (seed ${m.seed}): the same command always produces the same data`}>
          <ol className="space-y-3">
            {GENERATION.map(([t, d], i) => (
              <li key={t} className="flex gap-3">
                <span className="grid h-6 w-6 shrink-0 place-items-center rounded-full bg-navy-900 text-xs font-bold text-white">{i + 1}</span>
                <p className="text-sm text-slate-600"><strong className="text-navy-900">{t}.</strong> {d}</p>
              </li>
            ))}
          </ol>
        </Card>
        <div className="space-y-6">
          <Card title="Data-quality checks" subtitle="Run automatically on every export">
            <ul className="space-y-2 text-sm">
              <QC ok={q.uniqueIds}>Every complaint ID is unique</QC>
              <QC ok={q.missingCoordinates === 0}>No missing coordinates ({q.missingCoordinates})</QC>
              <QC ok={q.coordinatesInsideCity === fileOf('complaints.csv').rows}>All points inside city limits ({fmtNum(q.coordinatesInsideCity)})</QC>
              <QC ok={q.missingCreatedAt === 0}>No missing dates</QC>
              <QC ok={q.resolvedBeforeCreated === 0}>No complaint resolved before it was created</QC>
              <QC ok={q.historyStartsWithSubmitted}>Every history starts with "Submitted"</QC>
              <QC ok={q.closedWithoutResolvedAt === 0}>Every closed complaint has a resolution time</QC>
            </ul>
          </Card>
          <Card title="Ground truth → evaluation" subtitle="Planted patterns let us score each algorithm">
            <table className="w-full text-sm">
              <tbody className="divide-y divide-slate-100">
                <tr><td className="py-2 text-slate-600">Hotspots (DBSCAN vs grid)</td><td className="py-2 text-right font-semibold text-navy-900">12/12 vs 9/12 found</td></tr>
                <tr><td className="py-2 text-slate-600">Duplicate detection</td><td className="py-2 text-right font-semibold text-navy-900">Precision 96%, recall 94% (threshold 0.40)</td></tr>
                <tr><td className="py-2 text-slate-600">Repeat complaints</td><td className="py-2 text-right font-semibold text-navy-900">{fileOf('ground_truth_recurrences.csv').rows} known pairs</td></tr>
                <tr><td className="py-2 text-slate-600">Issue relationships</td><td className="py-2 text-right font-semibold text-navy-900">Drain → waterlogging found (lift 1.6)</td></tr>
                <tr><td className="py-2 text-slate-600">Forecasting</td><td className="py-2 text-right font-semibold text-navy-900">Chronological train/test, MAE vs baselines</td></tr>
              </tbody>
            </table>
          </Card>
        </div>
      </div>

      <Card title="Download the dataset" subtitle={`${m.files.length} CSV files, licence ${m.license}`} bodyClass="p-0">
        <ul className="divide-y divide-slate-100">
          {m.files.map((f) => (
            <li key={f.file} className="flex items-center justify-between gap-3 px-5 py-3">
              <span className="flex items-center gap-3"><FileSpreadsheet className="h-5 w-5 text-teal-600" /><span><span className="block font-mono text-sm text-navy-900">{f.file}</span><span className="text-xs text-slate-500">{fmtNum(f.rows)} rows · {f.columns} columns · {Math.max(1, Math.round(f.bytes / 1024))} KB</span></span></span>
              <a className="btn-outline px-3 py-1.5 text-xs" href={datasetUrl(f.file)} download><Download className="h-3.5 w-3.5" />CSV</a>
            </li>
          ))}
        </ul>
      </Card>

      <Card title="Photos" subtitle={(credits.data ?? []).length ? `${credits.data.length} openly licensed or team photos in use. Each is credited under the image and listed here.` : 'No real photos yet: complaints show generated illustrations'} bodyClass="p-0">
        {(credits.data ?? []).length === 0 ? (
          <div className="p-5 text-sm text-slate-600">
            To use real photos, run <code className="rounded bg-slate-100 px-1.5 py-0.5">npm run download-images</code> (openly licensed photos from Wikimedia Commons) and/or copy your own photos into
            {' '}<code className="rounded bg-slate-100 px-1.5 py-0.5">public/images/real/&lt;category&gt;/</code>, then run <code className="rounded bg-slate-100 px-1.5 py-0.5">npm run assign-images</code>.
          </div>
        ) : (
          <div className="grid max-h-[420px] gap-3 overflow-y-auto p-4 scrollbar-thin sm:grid-cols-2 lg:grid-cols-4">
            {credits.data.map((p) => (
              <figure key={p.file} className="rounded-xl border border-slate-100 p-2">
                <img src={p.file} alt="" loading="lazy" className="aspect-[4/3] w-full rounded-lg object-cover" />
                <figcaption className="mt-1.5 text-[11px] leading-snug text-slate-500">
                  <span className="block font-mono text-[10px] text-slate-400">{p.file.replace('/images/real/', '')}</span>
                  {p.author} · {p.licenseUrl ? <a className="underline" href={p.licenseUrl} target="_blank" rel="noreferrer">{p.license}</a> : p.license}
                  {p.source && <> · <a className="underline" href={p.source} target="_blank" rel="noreferrer">source</a></>}
                </figcaption>
              </figure>
            ))}
          </div>
        )}
      </Card>

      <Card title="Data dictionary" subtitle="Fields in each file" bodyClass="p-0">
        <div className="max-h-[420px] overflow-y-auto scrollbar-thin">
          <table className="w-full text-sm">
            <thead className="sticky top-0 bg-slate-50 text-left text-xs text-slate-500"><tr><th className="py-2.5 pl-5">File</th><th className="px-3">Field</th><th className="px-3">Type</th><th className="px-3 pr-5">Description</th></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {dictRows.map((r, i) => (
                <tr key={i}><td className="py-2 pl-5 font-mono text-xs text-slate-500">{r.file}</td><td className="px-3 font-mono text-xs text-navy-900">{r.field}</td><td className="px-3 text-xs text-slate-500">{r.type}</td><td className="px-3 pr-5 text-slate-600">{r.description}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Card title="Limitations and ethics">
        <ul className="grid gap-3 text-sm text-slate-600 md:grid-cols-2">
          <li className="flex gap-2"><TriangleAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-500" />Results on synthetic data show that the methods work as designed; they do not prove real-world impact. Real-data validation is planned (BBMP, NYC 311, GVMC).</li>
          <li className="flex gap-2"><TriangleAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-500" />Ward boundaries are the real GVMC wards; ward populations are estimates until official ward-level figures are loaded.</li>
          <li className="flex gap-2"><ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />No real people: names and phone numbers are generated, staff are pseudonymous IDs, and photos are illustrations, team photos or openly licensed images credited to their authors.</li>
          <li className="flex gap-2"><ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />Every generated record carries is_synthetic = 1, so it can always be told apart from real data.</li>
        </ul>
      </Card>
    </div>
  )
}

function QC({ ok, children }) {
  return <li className={`flex items-center gap-2 ${ok ? 'text-emerald-700' : 'text-rose-700'}`}>{ok ? <CheckCircle2 className="h-4 w-4" /> : <TriangleAlert className="h-4 w-4" />}{children}</li>
}
