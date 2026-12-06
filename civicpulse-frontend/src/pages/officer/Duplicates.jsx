import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { Check, Clock, Copy, MapPin, Ruler, Type, X } from 'lucide-react'
import PageHeader from '../../components/ui/PageHeader'
import Card from '../../components/ui/Card'
import Badge from '../../components/ui/Badge'
import Skeleton from '../../components/ui/Skeleton'
import EmptyState from '../../components/ui/EmptyState'
import { useData } from '../../hooks'
import { useAuth } from '../../context/AuthContext'
import { useToast } from '../../context/ToastContext'
import { getComplaintIndex, getDuplicates, getLookups, saveReview } from '../../services'
import { fmtDateTime, fmtHours } from '../../utils/format'

const TABS = ['Pending', 'Confirmed', 'Rejected', 'All']

export default function Duplicates() {
  const { user } = useAuth()
  const toast = useToast()
  const [version, setVersion] = useState(0)
  const [tab, setTab] = useState('Pending')
  const [threshold, setThreshold] = useState(0.5)

  const dups = useData(getDuplicates, [version])
  const index = useData(getComplaintIndex)
  const lookups = useData(getLookups)

  const counts = useMemo(() => Object.fromEntries(TABS.map((t) => [t, (dups.data ?? []).filter((d) => t === 'All' || d.status === t).length])), [dups.data])
  const eval_ = useMemo(() => {
    const d = dups.data ?? []
    const tp = d.filter((x) => x.score >= threshold && x.groundTruth === 'duplicate').length
    const fp = d.filter((x) => x.score >= threshold && x.groundTruth !== 'duplicate').length
    const fn = d.filter((x) => x.score < threshold && x.groundTruth === 'duplicate').length
    return { tp, fp, fn, precision: tp / (tp + fp || 1), recall: tp / (tp + fn || 1), flagged: tp + fp }
  }, [dups.data, threshold])

  const review = (d, status) => {
    saveReview(d.id, { status, reviewedBy: user.name })
    toast(status === 'Confirmed' ? `${d.b} grouped with ${d.a}` : `Pair ${d.id} marked as different issues`, status === 'Confirmed' ? 'success' : 'info')
    setVersion((v) => v + 1)
  }

  if (!dups.data || !index.data || !lookups.data) return <Skeleton className="h-[600px]" />
  const list = dups.data.filter((d) => tab === 'All' || d.status === tab)

  return (
    <div className="space-y-6">
      <PageHeader title="Duplicate Review" subtitle="Pairs of reports that may describe the same problem. Nothing is grouped until a reviewer confirms it." icon={Copy} />

      <div className="grid gap-6 lg:grid-cols-[1fr_340px]">
        <div>
          <div className="mb-4 flex flex-wrap gap-2">
            {TABS.map((t) => (
              <button key={t} onClick={() => setTab(t)} className={`rounded-xl px-4 py-2 text-sm font-semibold ${tab === t ? 'bg-navy-900 text-white' : 'bg-white text-slate-600 ring-1 ring-slate-200 hover:bg-slate-50'}`}>
                {t} <span className="ml-1 opacity-70">{counts[t]}</span>
              </button>
            ))}
          </div>
          {list.length === 0 ? <div className="card"><EmptyState icon={Check} title="All caught up" text="No pairs in this tab." /></div> : (
            <div className="space-y-4">
              {list.slice(0, 20).map((d) => <PairCard key={d.id} d={d} a={index.data[d.a]} b={index.data[d.b]} cat={lookups.data.category[d.category]} onReview={review} />)}
              {list.length > 20 && <p className="text-center text-sm text-slate-500">Showing the top 20 of {list.length} pairs by score.</p>}
            </div>
          )}
        </div>

        <div className="space-y-6">
          <Card title="How the score works" subtitle="Each part is scaled to 0–1">
            <ul className="space-y-2 text-sm text-slate-600">
              <li className="flex gap-2"><Ruler className="h-4 w-4 shrink-0 text-teal-600" /><span><strong>40%</strong> distance (closer than 100 m)</span></li>
              <li className="flex gap-2"><Clock className="h-4 w-4 shrink-0 text-teal-600" /><span><strong>30%</strong> time gap (within 7 days)</span></li>
              <li className="flex gap-2"><Type className="h-4 w-4 shrink-0 text-teal-600" /><span><strong>30%</strong> text similarity of descriptions</span></li>
            </ul>
            <p className="mt-3 text-xs text-slate-400">Only pairs of the same category are compared. Grouping keeps every report and the earliest deadline.</p>
          </Card>

          <Card title="Detector accuracy" subtitle="Measured against confirmed duplicate pairs">
            <label className="text-xs font-semibold text-slate-500">Flag as duplicate when score ≥ <span className="text-navy-900">{threshold.toFixed(2)}</span></label>
            <input type="range" min="0.3" max="0.9" step="0.05" value={threshold} onChange={(e) => setThreshold(Number(e.target.value))} className="mt-2 w-full accent-teal-600" aria-label="Duplicate score threshold" />
            <div className="mt-4 grid grid-cols-2 gap-3">
              <div className="rounded-xl bg-teal-50 p-3"><p className="text-xs text-teal-800">Precision</p><p className="text-2xl font-bold text-teal-800">{Math.round(eval_.precision * 100)}%</p></div>
              <div className="rounded-xl bg-navy-50 p-3"><p className="text-xs text-navy-900">Recall</p><p className="text-2xl font-bold text-navy-900">{Math.round(eval_.recall * 100)}%</p></div>
            </div>
            <p className="mt-3 text-xs text-slate-500">{eval_.flagged} pairs flagged · {eval_.tp} correct · {eval_.fp} false alarms · {eval_.fn} missed</p>
            <p className="mt-2 text-[11px] text-slate-400">Higher threshold → fewer false alarms but more missed duplicates.</p>
          </Card>
        </div>
      </div>
    </div>
  )
}

function PairCard({ d, a, b, cat, onReview }) {
  if (!a || !b) return null
  const pct = Math.round(d.score * 100)
  return (
    <div className="card p-5">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <span className="font-mono text-xs text-slate-500">{d.id}</span>
          <span className="flex items-center gap-1.5 text-sm font-semibold text-navy-900"><span className="h-2 w-2 rounded-full" style={{ background: cat.color }} />{cat.name}</span>
          <span className="flex items-center gap-1 text-xs text-slate-500"><MapPin className="h-3 w-3" />{d.wardName}</span>
        </div>
        <div className="flex items-center gap-2">
          <span className="text-xs text-slate-500">Match score</span>
          <div className="h-2 w-24 rounded-full bg-slate-100"><div className={`h-2 rounded-full ${pct >= 70 ? 'bg-teal-500' : pct >= 50 ? 'bg-amber-400' : 'bg-slate-400'}`} style={{ width: `${pct}%` }} /></div>
          <span className="text-sm font-bold text-navy-900">{pct}%</span>
        </div>
      </div>

      <div className="grid gap-3 md:grid-cols-2">
        {[a, b].map((c, i) => (
          <Link key={c.id} to={`/app/complaints/${c.id}`} className="flex gap-3 rounded-xl border border-slate-100 p-3 hover:bg-slate-50">
            <img src={c.photo} alt="" className="h-16 w-20 shrink-0 rounded-lg object-cover" />
            <div className="min-w-0">
              <p className="font-mono text-[11px] text-slate-500">{i === 0 ? 'Earlier' : 'Later'} · {c.id}</p>
              <p className="line-clamp-2 text-sm text-slate-700">{c.description}</p>
              <p className="mt-0.5 text-[11px] text-slate-400">{fmtDateTime(c.createdAt)} · {c.citizen}</p>
            </div>
          </Link>
        ))}
      </div>

      <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-2 text-xs">
          <Badge tone="neutral"><Ruler className="h-3 w-3" />{d.distanceM} m apart</Badge>
          <Badge tone="neutral"><Clock className="h-3 w-3" />{fmtHours(d.timeGapHours)} apart</Badge>
          <Badge tone="neutral"><Type className="h-3 w-3" />{Math.round(d.textSimilarity * 100)}% similar text</Badge>
        </div>
        {d.status === 'Pending' ? (
          <div className="flex gap-2">
            <button className="btn-outline py-2" onClick={() => onReview(d, 'Rejected')}><X className="h-4 w-4" />Different issues</button>
            <button className="btn-teal py-2" onClick={() => onReview(d, 'Confirmed')}><Check className="h-4 w-4" />Same issue · group</button>
          </div>
        ) : (
          <Badge tone={d.status === 'Confirmed' ? 'resolved' : 'neutral'}>{d.status}{d.reviewedBy ? ` by ${d.reviewedBy}` : ''}</Badge>
        )}
      </div>
    </div>
  )
}
