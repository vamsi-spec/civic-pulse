import { useEffect, useState } from 'react'
import { RotateCcw, Save, SlidersHorizontal } from 'lucide-react'
import PageHeader from '../../components/ui/PageHeader'
import Card from '../../components/ui/Card'
import Skeleton from '../../components/ui/Skeleton'
import { useData } from '../../hooks'
import { useAuth } from '../../context/AuthContext'
import { useToast } from '../../context/ToastContext'
import { getConfig, isLive, load, logAudit, saveConfig } from '../../services'

const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
const CAL = { workdays: [0, 1, 2, 3, 4, 5], holidays: [], safetyRoundTheClock: true }
const ESC = { enabled: true, level2AfterHours: 24, level3AfterHours: 72 }
const W_LABEL = { severity: 'Severity', overdue: 'Overdue', recurrence: 'Recurrence', population: 'Population density', reports: 'Report count' }

export default function Weights() {
  const { user, role } = useAuth()
  const toast = useToast()
  const cfg = useData(getConfig)
  const [c, setC] = useState(null)
  useEffect(() => { if (cfg.data && !c) setC(structuredClone(cfg.data)) }, [cfg.data, c])
  if (!c) return <Skeleton className="h-[500px]" />

  const total = Object.values(c.weights).reduce((a, b) => a + b, 0)
  const changed = JSON.stringify(c) !== JSON.stringify(cfg.data)
  const setIn = (group, key) => (e) => setC((x) => ({ ...x, [group]: { ...x[group], [key]: Number(e.target.value) } }))
  const cal = { ...CAL, ...c.slaCalendar }
  const esc = { ...ESC, ...c.escalation }
  const setCal = (patch) => setC((x) => ({ ...x, slaCalendar: { ...cal, ...patch } }))
  const setEsc = (patch) => setC((x) => ({ ...x, escalation: { ...esc, ...patch } }))
  const [holiday, setHoliday] = useState('')
  const escBad = !(esc.level2AfterHours > 0 && esc.level3AfterHours > esc.level2AfterHours)

  const save = async () => {
    const weights = Object.fromEntries(Object.entries(c.weights).map(([k, v]) => [k, Math.round((v / (total || 1)) * 100) / 100]))
    const next = { ...c, weights }
    try { await saveConfig(next) } catch { return } // live mode: the error banner shows why
    setC(next)
    logAudit({ actor: user.name, role: role.key, action: 'Config changed', details: `Weights ${Object.entries(weights).map(([k, v]) => `${k} ${v}`).join(', ')} · DBSCAN eps ${c.dbscan.epsM} m · duplicate ${c.duplicate.maxDistanceM} m` })
    toast('Settings saved. The Priority Queue now uses these weights.')
  }
  const reset = async () => setC(structuredClone(await load('config.json')))

  return (
    <div className="space-y-6">
      <PageHeader title="Weights & Thresholds" subtitle="Tune the explainable rules. Every change is versioned in the audit log." icon={SlidersHorizontal}
        actions={<><button className="btn-ghost py-2" onClick={reset}><RotateCcw className="h-4 w-4" />Defaults</button><button className="btn-primary py-2" disabled={!changed || escBad || !cal.workdays.length} onClick={save}><Save className="h-4 w-4" />Save</button></>} />

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Priority score weights" subtitle={`Weights are scaled to add up to 100% when you save (now ${Math.round(total * 100)}%)`}>
          <div className="space-y-4">
            {Object.keys(c.weights).map((k) => (
              <Range key={k} label={W_LABEL[k]} value={c.weights[k]} min={0} max={1} step={0.05} onChange={setIn('weights', k)} display={`${Math.round((c.weights[k] / (total || 1)) * 100)}%`} />
            ))}
          </div>
        </Card>
        <div className="space-y-6">
          <Card title="Hotspot clustering (DBSCAN)">
            <div className="space-y-4">
              <Range label="Neighbourhood radius (eps)" value={c.dbscan.epsM} min={50} max={400} step={10} onChange={setIn('dbscan', 'epsM')} display={`${c.dbscan.epsM} m`} />
              <Range label="Minimum complaints per cluster" value={c.dbscan.minSamples} min={3} max={15} step={1} onChange={setIn('dbscan', 'minSamples')} display={c.dbscan.minSamples} />
            </div>
          </Card>
          <Card title="Duplicate detection">
            <div className="space-y-4">
              <Range label="Maximum distance" value={c.duplicate.maxDistanceM} min={10} max={200} step={5} onChange={setIn('duplicate', 'maxDistanceM')} display={`${c.duplicate.maxDistanceM} m`} />
              <Range label="Maximum time gap" value={c.duplicate.maxHours} min={12} max={336} step={12} onChange={setIn('duplicate', 'maxHours')} display={`${c.duplicate.maxHours} h`} />
              <Range label="Minimum match score" value={c.duplicate.minScore ?? 0.4} min={0.2} max={0.9} step={0.05} onChange={setIn('duplicate', 'minScore')} display={(c.duplicate.minScore ?? 0.4).toFixed(2)} />
            </div>
          </Card>
          <Card title="Repeat-complaint matching">
            <Range label="Search radius after closure" value={c.recurrence.radiusM} min={25} max={300} step={5} onChange={setIn('recurrence', 'radiusM')} display={`${c.recurrence.radiusM} m`} />
            <p className="mt-3 text-xs text-slate-500">Windows checked: {c.recurrence.windowsDays.join(', ')} days</p>
          </Card>
        </div>
      </div>
      {isLive && (
        <div className="grid gap-6 lg:grid-cols-2">
          <Card title="Deadline calendar" subtitle="Deadlines count only working days. Safety issues can run round the clock.">
            <p className="text-sm font-medium text-navy-900">Working days</p>
            <div className="mt-2 flex flex-wrap gap-1.5">
              {DAYS.map((d, i) => {
                const on = cal.workdays.includes(i)
                return <button key={d} type="button" onClick={() => setCal({ workdays: on ? cal.workdays.filter((x) => x !== i) : [...cal.workdays, i].sort() })}
                  className={`rounded-lg border px-3 py-1.5 text-sm ${on ? 'border-teal-500 bg-teal-50 font-semibold text-teal-800' : 'border-slate-200 text-slate-500'}`}>{d}</button>
              })}
            </div>
            <label className="mt-4 flex items-center gap-2 text-sm text-slate-700">
              <input type="checkbox" className="accent-teal-600" checked={cal.safetyRoundTheClock} onChange={(e) => setCal({ safetyRoundTheClock: e.target.checked })} />
              Public-safety complaints run round the clock (holidays included)
            </label>
            <p className="mt-4 text-sm font-medium text-navy-900">Holidays ({cal.holidays.length})</p>
            <div className="mt-2 flex gap-2">
              <input type="date" className="input w-44" aria-label="Holiday date" value={holiday} onChange={(e) => setHoliday(e.target.value)} />
              <button type="button" className="btn-outline py-2" disabled={!holiday || cal.holidays.includes(holiday)}
                onClick={() => { setCal({ holidays: [...cal.holidays, holiday].sort() }); setHoliday('') }}>Add</button>
            </div>
            <div className="mt-2 flex max-h-32 flex-wrap gap-1.5 overflow-y-auto">
              {cal.holidays.map((h) => (
                <button key={h} type="button" title="Remove" onClick={() => setCal({ holidays: cal.holidays.filter((x) => x !== h) })}
                  className="rounded-full bg-slate-100 px-2.5 py-1 text-xs text-slate-700 hover:bg-rose-50 hover:text-rose-700">{h} ×</button>
              ))}
            </div>
          </Card>
          <Card title="Automatic escalation" subtitle="Level 1 ward officer at the deadline, then department head, then commissioner">
            <label className="flex items-center gap-2 text-sm text-slate-700">
              <input type="checkbox" className="accent-teal-600" checked={esc.enabled} onChange={(e) => setEsc({ enabled: e.target.checked })} />
              Escalate overdue complaints automatically (checked every 15 minutes)
            </label>
            <div className="mt-4 space-y-4">
              <Range label="Department head after" value={esc.level2AfterHours} min={4} max={168} step={4} onChange={(e) => setEsc({ level2AfterHours: Number(e.target.value) })} display={`${esc.level2AfterHours} working h past deadline`} />
              <Range label="Commissioner after" value={esc.level3AfterHours} min={8} max={336} step={4} onChange={(e) => setEsc({ level3AfterHours: Number(e.target.value) })} display={`${esc.level3AfterHours} working h past deadline`} />
            </div>
            {escBad && <p className="mt-3 text-xs text-rose-600">The commissioner level must come after the department head level.</p>}
          </Card>
        </div>
      )}
      <p className="text-xs text-slate-500">Saved weights change the Priority Queue straight away. Clustering and matching thresholds are used the next time the analysis jobs run.</p>
    </div>
  )
}

function Range({ label, value, min, max, step, onChange, display }) {
  return (
    <div>
      <div className="flex justify-between text-sm"><span className="font-medium text-navy-900">{label}</span><span className="tabular-nums text-slate-500">{display}</span></div>
      <input type="range" min={min} max={max} step={step} value={value} onChange={onChange} className="mt-1 w-full accent-teal-600" aria-label={label} aria-valuetext={String(display)} />
    </div>
  )
}
