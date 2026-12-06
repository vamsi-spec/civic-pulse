import { useMemo, useState } from 'react'
import { Info, Network } from 'lucide-react'
import PageHeader from '../../components/ui/PageHeader'
import Card from '../../components/ui/Card'
import Badge from '../../components/ui/Badge'
import Skeleton from '../../components/ui/Skeleton'
import { useData } from '../../hooks'
import { getRelationships } from '../../services'

const W = 560, H = 480, CX = W / 2, CY = H / 2, R = 180

export default function Relationships() {
  const { data } = useData(getRelationships)
  const [minLift, setMinLift] = useState(1.05)
  const [focus, setFocus] = useState(null)

  const layout = useMemo(() => {
    if (!data) return null
    const max = Math.max(...data.nodes.map((n) => n.count))
    const pos = Object.fromEntries(data.nodes.map((n, i) => {
      const a = (i / data.nodes.length) * 2 * Math.PI - Math.PI / 2
      return [n.id, { ...n, x: CX + R * Math.cos(a), y: CY + R * Math.sin(a), r: 14 + 18 * Math.sqrt(n.count / max) }]
    }))
    return pos
  }, [data])

  if (!data || !layout) return <Skeleton className="h-[600px]" />
  const rules = data.rules.filter((r) => r.lift >= minLift)
  const shown = focus ? rules.filter((r) => r.from === focus || r.to === focus) : rules
  const maxLift = Math.max(...data.rules.map((r) => r.lift))
  const name = (id) => layout[id].name

  // curved edge from a to b; opposite directions bend to opposite sides
  const edgePath = (a, b) => {
    const mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2
    const dx = b.x - a.x, dy = b.y - a.y, len = Math.hypot(dx, dy) || 1
    const cx = mx - (dy / len) * 30, cy = my + (dx / len) * 30
    const ex = b.x - (dx / len) * (b.r + 6), ey = b.y - (dy / len) * (b.r + 6)
    return `M${a.x},${a.y} Q${cx},${cy} ${ex},${ey}`
  }

  return (
    <div className="space-y-6">
      <PageHeader title="Issue Relationships" subtitle={`Issue types that tend to appear in the same ward within ${data.windowDays} days of each other, found with association rules over ${data.transactions} ward-periods`} icon={Network} />

      <div className="grid gap-6 xl:grid-cols-[1fr_420px]">
        <Card title="Category relationship graph" subtitle="Bigger circles have more complaints, thicker arrows a stronger link. Click a category to focus on it." action={focus && <button className="btn-ghost px-2 py-1 text-xs" onClick={() => setFocus(null)}>Clear focus</button>}>
          <svg viewBox={`0 0 ${W} ${H}`} className="w-full">
            <defs>
              <marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#1D4A7E" /></marker>
              <marker id="arrowDim" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#CBD5E1" /></marker>
            </defs>
            {rules.map((r, i) => {
              const on = !focus || r.from === focus || r.to === focus
              return (
                <path key={i} d={edgePath(layout[r.from], layout[r.to])} fill="none"
                  stroke={on ? '#2F6DB5' : '#E2E8F0'} strokeOpacity={on ? 0.85 : 0.6}
                  strokeWidth={1 + ((r.lift - 1) / (maxLift - 1 || 1)) * 6} markerEnd={on ? 'url(#arrow)' : 'url(#arrowDim)'}>
                  <title>{`${name(r.from)} → ${name(r.to)} · lift ${r.lift} · confidence ${Math.round(r.confidence * 100)}%`}</title>
                </path>
              )
            })}
            {Object.values(layout).map((n) => {
              const dim = focus && focus !== n.id && !rules.some((r) => (r.from === focus && r.to === n.id) || (r.to === focus && r.from === n.id))
              const lx = CX + (R + n.r + 18) * Math.cos(Math.atan2(n.y - CY, n.x - CX))
              const ly = CY + (R + n.r + 18) * Math.sin(Math.atan2(n.y - CY, n.x - CX))
              return (
                <g key={n.id} onClick={() => setFocus(focus === n.id ? null : n.id)} className="cursor-pointer" opacity={dim ? 0.3 : 1}>
                  <circle cx={n.x} cy={n.y} r={n.r} fill={n.color} stroke={focus === n.id ? '#1B2733' : '#fff'} strokeWidth={focus === n.id ? 4 : 2.5} />
                  <text x={n.x} y={n.y + 4} textAnchor="middle" fontSize="11" fontWeight="700" fill="#fff">{n.count}</text>
                  <text x={lx} y={ly} textAnchor={lx < CX - 10 ? 'end' : lx > CX + 10 ? 'start' : 'middle'} fontSize="12" fontWeight="600" fill="#1B2733">{n.name}</text>
                </g>
              )
            })}
          </svg>
          <div className="mt-2 flex items-center gap-3">
            <label className="text-xs font-semibold text-slate-500">Minimum lift: {minLift.toFixed(2)}</label>
            <input type="range" min="1" max="1.5" step="0.01" value={minLift} onChange={(e) => setMinLift(Number(e.target.value))} className="flex-1 accent-teal-600" aria-label="Minimum lift" />
          </div>
        </Card>

        <div className="space-y-6">
          <Card title={focus ? `Rules involving ${name(focus)}` : 'Strongest rules'} subtitle="If the first issue appears, how often does the second follow?" bodyClass="max-h-[440px] overflow-y-auto scrollbar-thin p-0">
            <table className="w-full text-sm">
              <thead className="sticky top-0 bg-slate-50 text-left text-xs text-slate-500"><tr><th className="py-2.5 pl-5">Rule</th><th className="py-2.5 text-right">Conf.</th><th className="py-2.5 text-right">Lift</th><th className="py-2.5 pr-5 text-right">Lag</th></tr></thead>
              <tbody className="divide-y divide-slate-100">
                {shown.map((r, i) => (
                  <tr key={i} className="hover:bg-slate-50">
                    <td className="py-2.5 pl-5"><span className="font-medium text-navy-900">{name(r.from)}</span> <span className="text-slate-400">→</span> <span className="font-medium text-navy-900">{name(r.to)}</span></td>
                    <td className="py-2.5 text-right tabular-nums">{Math.round(r.confidence * 100)}%</td>
                    <td className="py-2.5 text-right"><Badge tone={r.lift >= 1.3 ? 'teal' : 'neutral'}>{r.lift.toFixed(2)}</Badge></td>
                    <td className="py-2.5 pr-5 text-right text-xs text-slate-500">{r.lagWeeks ? `${r.lagWeeks} wk` : 'same'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
          <Card title="Reading the numbers">
            <ul className="space-y-2 text-sm text-slate-600">
              <li><strong>Support</strong>: how often both issues appear in the same ward-window.</li>
              <li><strong>Confidence</strong>: when the first appears, the share of times the second also appears.</li>
              <li><strong>Lift</strong>: how much more often they appear together than by chance (1.0 = no link).</li>
              <li><strong>Lag</strong>: the typical delay, e.g. blocked drains followed by waterlogging a week later.</li>
            </ul>
            <p className="mt-3 flex gap-2 rounded-xl bg-amber-50 px-3 py-2.5 text-xs text-amber-900"><Info className="h-4 w-4 shrink-0" />These are candidate relationships to investigate, not proven causes.</p>
          </Card>
        </div>
      </div>
    </div>
  )
}
