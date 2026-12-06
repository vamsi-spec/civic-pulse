import { useEffect, useState } from 'react'
import { ArrowDown, ArrowUp, Gauge } from 'lucide-react'
import Card from '../ui/Card'
import Badge from '../ui/Badge'
import { getSlaRisk } from '../../services/mlService'

const TONE = { High: 'overdue', Medium: 'medium', Low: 'resolved' }

// Complaint page: chance of missing the deadline and the main reasons (deadline-risk model, live mode only).
export default function SlaRiskCard({ code }) {
  const [state, setState] = useState({ data: null, error: null })

  useEffect(() => {
    let alive = true
    getSlaRisk(code)
      .then((data) => alive && setState({ data, error: null }))
      .catch((error) => alive && setState({ data: null, error }))
    return () => { alive = false }
  }, [code])

  const { data, error } = state
  if (!data && !error) return null
  if (error) {
    return <Card title="Deadline risk"><p className="text-sm text-slate-500">{error.message}</p></Card>
  }
  const pct = Math.round(data.probability * 100)
  return (
    <Card title="Deadline risk" subtitle="Chance this complaint is resolved after its deadline" action={<Badge tone={TONE[data.level]}>{data.level}</Badge>}>
      <div className="flex items-center gap-3">
        <Gauge className="h-5 w-5 text-slate-400" />
        <div className="h-2.5 flex-1 overflow-hidden rounded-full bg-slate-100">
          <div className={`h-full rounded-full ${data.level === 'High' ? 'bg-rose-500' : data.level === 'Medium' ? 'bg-amber-500' : 'bg-emerald-500'}`} style={{ width: `${pct}%` }} />
        </div>
        <span className="w-12 text-right font-semibold tabular-nums text-navy-900">{pct}%</span>
      </div>
      {data.outcome && <p className="mt-2 text-xs text-slate-500">Actual outcome: {data.outcome}.</p>}
      <p className="mt-4 text-xs font-semibold text-slate-500">Main reasons</p>
      <ul className="mt-1.5 space-y-1.5">
        {data.reasons.map((r) => (
          <li key={r.feature} className="flex items-center gap-2 text-sm">
            {r.effect > 0 ? <ArrowUp className="h-3.5 w-3.5 text-rose-500" /> : <ArrowDown className="h-3.5 w-3.5 text-emerald-600" />}
            <span className="text-navy-900">{r.feature}</span>
            <span className="text-slate-500">{r.value}</span>
            <span className="ml-auto text-xs text-slate-400">{r.direction}</span>
          </li>
        ))}
      </ul>
      <p className="mt-4 text-[11px] leading-snug text-slate-400">{data.model} · {data.method} · ROC-AUC {data.rocAuc}. {data.note}</p>
    </Card>
  )
}
