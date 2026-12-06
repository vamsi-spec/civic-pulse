import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowDown, ArrowUp, ListOrdered, Minus, RotateCcw, ShieldAlert } from 'lucide-react'
import PageHeader from '../../components/ui/PageHeader'
import Card from '../../components/ui/Card'
import Badge from '../../components/ui/Badge'
import Skeleton from '../../components/ui/Skeleton'
import { useData } from '../../hooks'
import { useFilters } from '../../context/FilterContext'
import { getComplaints, getConfig, getLookups, appNow } from '../../services'
import { fmtHours, statusTone, timeAgo } from '../../utils/format'

const LABELS = { severity: 'Severity', overdue: 'Overdue', recurrence: 'Recurrence', population: 'Population', reports: 'Report count' }
const HELP = { severity: 'How serious the issue type is', overdue: 'How far past the deadline', recurrence: 'Came back after a repair', population: 'Ward population density', reports: 'Related reports grouped together' }

const score = (c, w) => {
  const total = Object.values(w).reduce((a, b) => a + b, 0) || 1
  return (Object.entries(w).reduce((s, [k, v]) => s + v * (c.priorityComponents[k] ?? 0), 0) / total) * 100
}

// Spearman rank correlation between two orderings of the same ids
function spearman(idsA, idsB) {
  const n = idsA.length
  if (n < 2) return 1
  const rankB = Object.fromEntries(idsB.map((id, i) => [id, i]))
  const d2 = idsA.reduce((s, id, i) => s + (i - rankB[id]) ** 2, 0)
  return 1 - (6 * d2) / (n * (n * n - 1))
}

export default function PriorityQueue() {
  const { ward } = useFilters()
  const config = useData(getConfig)
  const lookups = useData(getLookups)
  const open = useData(() => getComplaints({ ward, status: 'open' }), [ward])
  const [weights, setWeights] = useState(null)
  useEffect(() => { if (config.data && !weights) setWeights(config.data.weights) }, [config.data, weights])

  const ranked = useMemo(() => {
    if (!open.data || !weights) return null
    const items = open.data.filter((c) => !c.safety)
    const base = [...items].sort((a, b) => score(b, config.data.weights) - score(a, config.data.weights)).map((c) => c.id)
    const baseRank = Object.fromEntries(base.map((id, i) => [id, i]))
    const now = items.map((c) => ({ ...c, live: score(c, weights) })).sort((a, b) => b.live - a.live)
    return { list: now.map((c, i) => ({ ...c, rank: i, move: baseRank[c.id] - i })), rho: spearman(now.map((c) => c.id), base) }
  }, [open.data, weights, config.data])

  if (!config.data || !lookups.data || !weights) return <Skeleton className="h-[600px]" />
  const safety = (open.data ?? []).filter((c) => c.safety)
  const totalW = Object.values(weights).reduce((a, b) => a + b, 0)
  const changed = JSON.stringify(weights) !== JSON.stringify(config.data.weights)

  return (
    <div className="space-y-6">
      <PageHeader title="Priority Queue" subtitle={`Open complaints in ${ward === 'all' ? 'all wards' : `ward ${ward}`}, ranked by a score you can break down`} icon={ListOrdered} />

      <div className="grid gap-6 xl:grid-cols-[340px_1fr]">
        <div className="space-y-6">
          <Card title="Adjust weights" subtitle="The list re-ranks instantly" action={changed && <button className="btn-ghost px-2 py-1 text-xs" onClick={() => setWeights(config.data.weights)}><RotateCcw className="h-3.5 w-3.5" />Reset</button>}>
            <div className="space-y-5">
              {Object.keys(weights).map((k) => (
                <div key={k}>
                  <div className="flex justify-between text-sm"><span className="font-medium text-navy-900">{LABELS[k]}</span><span className="tabular-nums text-slate-500">{Math.round((weights[k] / (totalW || 1)) * 100)}%</span></div>
                  <input type="range" min="0" max="1" step="0.05" value={weights[k]} onChange={(e) => setWeights((w) => ({ ...w, [k]: Number(e.target.value) }))} className="mt-1 w-full accent-teal-600" aria-label={`${LABELS[k]} weight`} />
                  <p className="text-[11px] text-slate-400">{HELP[k]}</p>
                </div>
              ))}
            </div>
          </Card>
          {ranked && (
            <Card title="Ranking stability">
              <p className="text-3xl font-bold text-navy-900">{ranked.rho.toFixed(2)}</p>
              <p className="mt-1 text-xs text-slate-500">Spearman rank correlation with the default weights (1 = same order). A high value means the ranking is not overly sensitive to the exact weights chosen.</p>
            </Card>
          )}
        </div>

        <div className="space-y-6">
          {safety.length > 0 && (
            <div className="card border-red-200 bg-red-50/60 p-4">
              <p className="mb-3 flex items-center gap-2 text-sm font-semibold text-red-800"><ShieldAlert className="h-4 w-4" />Safety hazards always come first ({safety.length})</p>
              <div className="grid gap-2 md:grid-cols-2">
                {safety.map((c) => (
                  <Link key={c.id} to={`/app/complaints/${c.id}`} className="flex items-center justify-between rounded-xl bg-white px-3 py-2 text-sm ring-1 ring-red-100 hover:ring-red-300">
                    <span><span className="font-mono text-xs text-slate-500">{c.id}</span> · {lookups.data.category[c.category].name}</span>
                    <span className="text-xs text-slate-500">{c.wardName} · {timeAgo(c.createdAt)}</span>
                  </Link>
                ))}
              </div>
            </div>
          )}

          <Card title={ranked ? `${ranked.list.length} open complaints` : 'Loading…'} subtitle="Arrows show movement compared with the default weights" bodyClass="p-0">
            {!ranked ? <div className="p-5"><Skeleton className="h-96" /></div> : (
              <div className="overflow-x-auto">
                <div className="flex flex-wrap gap-x-4 gap-y-1 px-5 py-2.5 text-[11px] text-slate-500">
                  {Object.keys(LABELS).map((k) => <span key={k} className="flex items-center gap-1.5"><span className="h-2 w-2 rounded-full" style={{ background: COLORS[k] }} />{LABELS[k]}</span>)}
                </div>
                <table className="w-full text-sm">
                  <thead className="bg-slate-50 text-left text-xs text-slate-500">
                    <tr><th className="py-3 pl-5 pr-2">#</th><th className="px-2 py-3">Move</th><th className="px-3 py-3">Complaint</th><th className="px-3 py-3">Score breakdown</th><th className="px-3 py-3">Score</th><th className="px-3 py-3 pr-5">Status</th></tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {ranked.list.slice(0, 30).map((c) => {
                      const cat = lookups.data.category[c.category]
                      return (
                        <tr key={c.id} className="hover:bg-slate-50/60">
                          <td className="py-3 pl-5 pr-2 font-bold text-navy-900">{c.rank + 1}</td>
                          <td className="px-2 py-3"><Move n={c.move} /></td>
                          <td className="px-3 py-3">
                            <Link to={`/app/complaints/${c.id}`} className="font-medium text-navy-900 hover:text-teal-700">{cat.name}</Link>
                            <p className="text-xs text-slate-500"><span className="font-mono">{c.id}</span> · {c.wardName} · {c.overdue ? <span className="text-rose-600">overdue</span> : `due in ${fmtHours((new Date(c.dueAt) - appNow()) / 36e5)}`}</p>
                          </td>
                          <td className="px-3 py-3"><Breakdown c={c} weights={weights} /></td>
                          <td className="px-3 py-3 text-lg font-bold tabular-nums text-navy-900">{Math.round(c.live)}</td>
                          <td className="px-3 py-3 pr-5"><Badge tone={statusTone(c.status)}>{c.status}</Badge></td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
                <p className="border-t border-slate-100 px-5 py-3 text-xs text-slate-500">Showing the top 30. Scores are relative and meant to support, not replace, officer judgement.</p>
              </div>
            )}
          </Card>
        </div>
      </div>
    </div>
  )
}

const COLORS = { severity: '#1B2733', overdue: '#F43F5E', recurrence: '#F59E0B', population: '#2F6DB5', reports: '#8B5CF6' }
function Breakdown({ c, weights }) {
  const total = Object.values(weights).reduce((a, b) => a + b, 0) || 1
  return (
    <div className="flex h-2.5 w-40 overflow-hidden rounded-full bg-slate-100" title={Object.keys(weights).map((k) => `${LABELS[k]}: ${Math.round((weights[k] * (c.priorityComponents[k] ?? 0) / total) * 100)}`).join(' · ')}>
      {Object.keys(weights).map((k) => <div key={k} style={{ width: `${(weights[k] * (c.priorityComponents[k] ?? 0) / total) * 100}%`, background: COLORS[k] }} />)}
    </div>
  )
}

function Move({ n }) {
  if (!n) return <Minus className="h-4 w-4 text-slate-300" />
  return n > 0
    ? <span className="flex items-center text-xs font-semibold text-emerald-600"><ArrowUp className="h-3.5 w-3.5" />{n}</span>
    : <span className="flex items-center text-xs font-semibold text-rose-600"><ArrowDown className="h-3.5 w-3.5" />{-n}</span>
}
