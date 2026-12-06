import { useEffect, useMemo, useState } from 'react'
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Calculator, FlaskConical, Play, Trophy } from 'lucide-react'
import PageHeader from '../../components/ui/PageHeader'
import Card from '../../components/ui/Card'
import Skeleton from '../../components/ui/Skeleton'
import { SimpleBar } from '../../components/charts/Charts'
import { useData } from '../../hooks'
import { getCategories, getComplaints, isLive, appNow, runSimulationOnServer } from '../../services'
import { POLICIES, REPAIR_HOURS, runSimulation } from '../../utils/simulator'

const COLORS = { oldest: '#94A3B8', severity: '#F59E0B', safety: '#EF4444', civicpulse: '#2F6DB5', greedy: '#8B5CF6', ilp: '#1B2733' }
const DEFAULTS = { crews: 3, hoursPerDay: 7, days: 30, demand: 1, seeds: 3 }

export default function Simulator() {
  const all = useData(() => getComplaints({}), [])
  const cats = useData(getCategories)
  const [params, setParams] = useState(DEFAULTS)
  const [results, setResults] = useState(null)
  const [running, setRunning] = useState(false)

  const run = () => {
    if (!all.data || !cats.data) return
    setRunning(true)
    if (isLive) {
      runSimulationOnServer(params)
        .then((r) => setResults({ params, rows: r.rows, solver: r.solver }))
        .catch((err) => window.dispatchEvent(new CustomEvent('civicpulse:error', { detail: err.message })))
        .finally(() => setRunning(false))
      return
    }
    setTimeout(() => {
      const backlog = all.data.filter((c) => c.isOpen)
      setResults({ params, rows: runSimulation({ backlog, history: all.data, categories: cats.data, referenceDate: appNow(), params }) })
      setRunning(false)
    }, 30)
  }
  useEffect(() => { if (all.data && cats.data && !results) run() }, [all.data, cats.data]) // eslint-disable-line react-hooks/exhaustive-deps

  const backlogData = useMemo(() => {
    if (!results) return []
    return Array.from({ length: results.params.days + 1 }, (_, d) => ({ day: d, ...Object.fromEntries(results.rows.map((r) => [r.id, r.backlogSeries[d]])) }))
  }, [results])

  const best = (key, lower = true) => results && results.rows.reduce((b, r) => ((lower ? r[key] < b[key] : r[key] > b[key]) ? r : b)).id
  const set = (k) => (e) => setParams((p) => ({ ...p, [k]: Number(e.target.value) }))
  const capacity = params.crews * params.hoursPerDay

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-center gap-2 rounded-2xl bg-violet-600 px-4 py-2.5 text-sm font-semibold text-white"><FlaskConical className="h-4 w-4" />SIMULATED OUTCOMES · results depend on the assumptions below and are not actual savings</div>
      <PageHeader title="Resource Simulator" subtitle="Compare how different job-selection policies would perform with the same crews, backlog and new complaints" icon={Calculator} />

      <div className="grid gap-6 xl:grid-cols-[320px_1fr]">
        <Card title="Assumptions">
          <div className="space-y-5">
            <Slider label="Field crews" value={params.crews} min={1} max={10} step={1} onChange={set('crews')} />
            <Slider label="Working hours per crew per day" value={params.hoursPerDay} min={4} max={10} step={1} onChange={set('hoursPerDay')} />
            <Slider label="Days to simulate" value={params.days} min={7} max={60} step={1} onChange={set('days')} />
            <Slider label="Complaint demand" value={params.demand} min={0.6} max={1.6} step={0.1} onChange={set('demand')} format={(v) => `${Math.round(v * 100)}% of last 90 days`} />
            <div className="rounded-xl bg-slate-50 p-3 text-xs text-slate-600">
              Capacity: <strong className="text-navy-900">{capacity} crew-hours/day</strong><br />
              Starting backlog: <strong className="text-navy-900">{all.data ? all.data.filter((c) => c.isOpen).length : '…'} open complaints</strong><br />
              Averaged over {params.seeds} random runs with identical arrivals for every policy.
            </div>
            <button className="btn-primary w-full" onClick={run} disabled={running || !all.data}><Play className="h-4 w-4" />{running ? 'Running…' : 'Run simulation'}</button>
            <details className="text-xs text-slate-500">
              <summary className="cursor-pointer font-semibold text-navy-900">Repair time per job</summary>
              <ul className="mt-2 grid grid-cols-2 gap-1">
                {cats.data?.map((c) => <li key={c.id}>{c.name}: {REPAIR_HOURS[c.id]} h</li>)}
              </ul>
            </details>
          </div>
        </Card>

        <div className="space-y-6">
          {!results ? <Skeleton className="h-96" /> : (
            <>
              <Card title="Results" subtitle={`${results.params.crews} crews working ${results.params.hoursPerDay} hours a day for ${results.params.days} days at ${Math.round(results.params.demand * 100)}% of normal demand. The trophy marks the best result in each column.`} bodyClass="p-0">
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead className="bg-slate-50 text-left text-xs text-slate-500">
                      <tr><th className="py-3 pl-5">Policy</th><th className="px-3 py-3 text-right">Jobs done</th><th className="px-3 py-3 text-right">Avg wait</th><th className="px-3 py-3 text-right">95th % wait</th><th className="px-3 py-3 text-right">Safety wait</th><th className="px-3 py-3 text-right">New fixed on time</th><th className="px-3 py-3 pr-5 text-right">Backlog at end</th></tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {results.rows.map((r) => (
                        <tr key={r.id} className={r.id === 'civicpulse' ? 'bg-teal-50/50' : ''}>
                          <td className="py-3 pl-5"><span className="flex items-center gap-2 font-medium text-navy-900"><span className="h-2.5 w-2.5 rounded-full" style={{ background: COLORS[r.id] }} />{r.name}</span><span className="ml-[18px] text-[11px] text-slate-400">{r.desc}</span></td>
                          <Cell v={r.jobsDone} win={best('jobsDone', false) === r.id} />
                          <Cell v={`${(r.avgWaitHours / 24).toFixed(1)} d`} win={best('avgWaitHours') === r.id} />
                          <Cell v={`${(r.p95WaitHours / 24).toFixed(1)} d`} win={best('p95WaitHours') === r.id} />
                          <Cell v={r.safetyWaitHours < 48 ? `${Math.round(r.safetyWaitHours)} h` : `${(r.safetyWaitHours / 24).toFixed(1)} d`} win={best('safetyWaitHours') === r.id} warn={r.unfinishedSafety > 0} />
                          <Cell v={`${Math.round(r.onTimeNewPct)}%`} win={best('onTimeNewPct', false) === r.id} />
                          <Cell v={r.endBacklog} win={best('endBacklog') === r.id} last />
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Card>

              <div className="grid gap-6 lg:grid-cols-2">
                <Card title="Open backlog over time">
                  <ResponsiveContainer width="100%" height={260}>
                    <LineChart data={backlogData} margin={{ top: 8, right: 10, left: -18, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                      <XAxis dataKey="day" tick={{ fontSize: 11, fill: '#64748B' }} tickLine={false} axisLine={false} />
                      <YAxis tick={{ fontSize: 11, fill: '#64748B' }} tickLine={false} axisLine={false} />
                      <Tooltip contentStyle={{ borderRadius: 12, fontSize: 12 }} labelFormatter={(d) => `Day ${d}`} />
                      <Legend iconType="circle" wrapperStyle={{ fontSize: 11 }} />
                      {POLICIES.map((p) => <Line key={p.id} type="monotone" dataKey={p.id} name={p.name} stroke={COLORS[p.id]} strokeWidth={p.id === 'civicpulse' ? 3 : 1.8} dot={false} />)}
                    </LineChart>
                  </ResponsiveContainer>
                </Card>
                <Card title="Average waiting time (days)" subtitle="All jobs vs public-safety jobs">
                  <SimpleBar
                    data={results.rows.map((r) => ({ name: r.name.split(' ')[0], 'All jobs': +(r.avgWaitHours / 24).toFixed(1), 'Safety jobs': +(r.safetyWaitHours / 24).toFixed(1) }))}
                    xKey="name" height={260}
                    bars={[{ key: 'All jobs', name: 'All jobs', color: '#1B2733' }, { key: 'Safety jobs', name: 'Safety jobs', color: '#EF4444' }]}
                  />
                </Card>
              </div>

              <Card title="What this shows">
                <ul className="space-y-2 text-sm text-slate-600">
                  <li>• <strong>Oldest first</strong> feels fair but leaves dangerous hazards waiting behind old, minor jobs.</li>
                  <li>• <strong>CivicPulse score</strong> handles safety immediately, then works on the most important jobs; the trade-off is that some low-priority old jobs wait longer.</li>
                  <li>• <strong>Greedy</strong> and <strong>Optimised (ILP)</strong> complete the most jobs by favouring quick ones, but can delay hazards that take longer to fix.</li>
                  <li>• Try fewer crews or higher demand to see how the policies diverge under pressure.</li>
                </ul>
              </Card>
            </>
          )}
        </div>
      </div>
    </div>
  )
}

function Slider({ label, value, min, max, step, onChange, format }) {
  return (
    <div>
      <div className="flex justify-between text-sm"><span className="font-medium text-navy-900">{label}</span><span className="tabular-nums text-slate-500">{format ? format(value) : value}</span></div>
      <input type="range" min={min} max={max} step={step} value={value} onChange={onChange} className="mt-1 w-full accent-teal-600" aria-label={label} aria-valuetext={String(format ? format(value) : value)} />
    </div>
  )
}

function Cell({ v, win, warn, last }) {
  return (
    <td className={`px-3 py-3 text-right tabular-nums ${last ? 'pr-5' : ''} ${win ? 'font-bold text-teal-700' : warn ? 'text-rose-600' : 'text-slate-700'}`}>
      {win && <Trophy className="mr-1 inline h-3.5 w-3.5 text-amber-500" />}{v}
    </td>
  )
}
