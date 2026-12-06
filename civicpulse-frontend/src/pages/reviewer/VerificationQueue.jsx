import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { CheckCircle2, ExternalLink, MapPin, RotateCcw, ShieldCheck, TriangleAlert, User, FileQuestion } from 'lucide-react'
import PageHeader from '../../components/ui/PageHeader'
import Card from '../../components/ui/Card'
import Badge from '../../components/ui/Badge'
import Skeleton from '../../components/ui/Skeleton'
import EmptyState from '../../components/ui/EmptyState'
import PhotoCredit from '../../components/ui/PhotoCredit'
import { useData } from '../../hooks'
import { useAuth } from '../../context/AuthContext'
import { useToast } from '../../context/ToastContext'
import { changeStatus, getEvidence, getLookups, isLive, saveReview } from '../../services'
import { fmtDateTime } from '../../utils/format'

const TONE = { 'Pending Review': 'open', Approved: 'resolved', 'More Evidence Requested': 'medium', Reopened: 'overdue' }

export default function VerificationQueue() {
  const { user } = useAuth()
  const toast = useToast()
  const [version, setVersion] = useState(0)
  const [tab, setTab] = useState('pending')
  const [selectedId, setSelectedId] = useState(null)
  const [comment, setComment] = useState('')
  const ev = useData(getEvidence, [version])
  const lookups = useData(getLookups)

  const list = useMemo(() => (ev.data ?? []).filter((e) => (tab === 'pending' ? e.status === 'Pending Review' : e.status !== 'Pending Review')), [ev.data, tab])
  const selected = list.find((e) => e.id === selectedId) ?? list[0]

  const decide = async (e, decision) => {
    const note = comment.trim()
    const saved = await saveReview(e.id, { status: decision, reviewer: user.name, comment: note })
    if (isLive) {
      if (!saved) return // refused by the server; the error banner says why
    } else {
      // demo mode: update the complaint here (in live mode the server does it with the decision)
      if (decision === 'Approved') await changeStatus(e.complaintId, 'Closed', user.name, note || 'Verified with evidence')
      if (decision === 'Reopened') await changeStatus(e.complaintId, 'Reopened', user.name, note || 'After-photo does not show completed repair')
      if (decision === 'More Evidence Requested') await changeStatus(e.complaintId, 'In Progress', user.name, note || 'More evidence requested from field staff')
    }
    toast(decision === 'Approved' ? `${e.complaintId} verified and closed` : decision === 'Reopened' ? `${e.complaintId} reopened` : `More evidence requested for ${e.complaintId}`, decision === 'Approved' ? 'success' : 'info')
    setComment('')
    setSelectedId(null)
    setVersion((v) => v + 1)
  }

  if (!ev.data || !lookups.data) return <Skeleton className="h-[600px]" />
  const pendingCount = ev.data.filter((e) => e.status === 'Pending Review').length

  return (
    <div className="space-y-6">
      <PageHeader title="Verification Queue" subtitle="Check the before and after photos before a complaint is closed. Every decision is logged." icon={ShieldCheck} />

      <div className="flex gap-2">
        {[['pending', `Waiting for review (${pendingCount})`], ['done', 'Reviewed']].map(([k, l]) => (
          <button key={k} onClick={() => { setTab(k); setSelectedId(null) }} className={`rounded-xl px-4 py-2 text-sm font-semibold ${tab === k ? 'bg-navy-900 text-white' : 'bg-white text-slate-600 ring-1 ring-slate-200'}`}>{l}</button>
        ))}
      </div>

      {list.length === 0 ? <div className="card"><EmptyState icon={CheckCircle2} title="Queue is empty" text="Nothing is waiting for review." /></div> : (
        <div className="grid gap-6 xl:grid-cols-[340px_1fr]">
          <Card bodyClass="max-h-[640px] overflow-y-auto scrollbar-thin p-2">
            <ul className="space-y-1">
              {list.map((e) => {
                const cat = lookups.data.category[e.category]
                const warn = !e.checks.locationOk || !e.checks.timeOrderOk
                return (
                  <li key={e.id}>
                    <button onClick={() => setSelectedId(e.id)} className={`flex w-full items-center gap-3 rounded-xl p-2.5 text-left ${selected?.id === e.id ? 'bg-teal-50 ring-1 ring-teal-300' : 'hover:bg-slate-50'}`}>
                      <img src={e.afterPhoto} alt="" className="h-12 w-16 shrink-0 rounded-lg object-cover" />
                      <div className="min-w-0 flex-1">
                        <p className="font-mono text-[11px] text-slate-500">{e.complaintId}{e.id.startsWith('EV-N') && <span className="ml-1 font-sans font-semibold text-teal-700">· new</span>}</p>
                        <p className="truncate text-sm font-semibold text-navy-900">{cat.name}</p>
                        <p className="truncate text-xs text-slate-500">{e.wardName} · {e.staff}</p>
                      </div>
                      {warn ? <TriangleAlert className="h-4 w-4 shrink-0 text-amber-500" /> : tab === 'done' ? <Badge tone={TONE[e.status]}>{e.status.split(' ')[0]}</Badge> : null}
                    </button>
                  </li>
                )
              })}
            </ul>
          </Card>

          {selected && (
            <Card
              title={`${lookups.data.category[selected.category].name} · ${selected.complaintId}`}
              subtitle={`Ward ${selected.ward}, ${selected.wardName}`}
              action={<Link to={`/app/complaints/${selected.complaintId}`} className="btn-ghost px-2 py-1 text-xs">Complaint <ExternalLink className="h-3.5 w-3.5" /></Link>}
            >
              <div className="grid gap-4 md:grid-cols-2">
                {[['Before', selected.beforePhoto, selected.beforeAt, selected.beforeCredit], ['After', selected.afterPhoto, selected.afterAt, selected.afterCredit]].map(([l, src, at, credit]) => (
                  <figure key={l}>
                    <img src={src} alt={`${l} repair`} className="aspect-[4/3] w-full rounded-xl object-cover ring-1 ring-slate-200" />
                    <figcaption className="mt-1.5 text-xs text-slate-500"><strong className="text-navy-900">{l}</strong> · {fmtDateTime(at)}<PhotoCredit credit={credit} /></figcaption>
                  </figure>
                ))}
              </div>

              <div className="mt-5 grid gap-3 sm:grid-cols-3">
                <CheckBox ok={selected.checks.locationOk} title="Location" text={`${selected.distanceFromComplaintM} m from complaint (limit 100 m)`} />
                <CheckBox ok={selected.checks.timeOrderOk} title="Timing" text="After-photo taken after before-photo" />
                <CheckBox ok={selected.checks.exifPresent} title="Photo metadata" text={selected.checks.exifPresent ? 'EXIF data present' : 'No EXIF data (browser upload)'} soft />
              </div>

              <div className="mt-5 grid gap-2 text-sm sm:grid-cols-2">
                <p className="flex items-center gap-2 text-slate-600"><User className="h-4 w-4 text-slate-400" />Uploaded by {selected.staff}</p>
                <p className="flex items-center gap-2 text-slate-600"><MapPin className="h-4 w-4 text-slate-400" />{selected.gps[0].toFixed(5)}, {selected.gps[1].toFixed(5)}</p>
              </div>
              <p className="mt-3 rounded-xl bg-slate-50 px-4 py-3 text-sm text-slate-700"><span className="text-xs font-semibold text-slate-400">Field notes</span><br />{selected.notes}</p>

              {selected.status === 'Pending Review' ? (
                <>
                  <textarea className="input mt-5 h-20" aria-label="Comment for the field team" placeholder="Comment for the field team (optional)" value={comment} onChange={(e) => setComment(e.target.value)} />
                  <div className="mt-3 flex flex-wrap justify-end gap-2">
                    <button className="btn-outline" onClick={() => decide(selected, 'More Evidence Requested')}><FileQuestion className="h-4 w-4" />Request more evidence</button>
                    <button className="btn bg-rose-600 text-white hover:bg-rose-700" onClick={() => decide(selected, 'Reopened')}><RotateCcw className="h-4 w-4" />Reopen</button>
                    <button className="btn-teal" onClick={() => decide(selected, 'Approved')}><CheckCircle2 className="h-4 w-4" />Approve & close</button>
                  </div>
                  <p className="mt-3 text-xs text-slate-400">Approval confirms the evidence is acceptable. It does not certify repair quality; a site inspection may still be needed.</p>
                </>
              ) : (
                <p className="mt-5 text-sm">Decision: <Badge tone={TONE[selected.status]}>{selected.status}</Badge>{selected.reviewer && <span className="ml-2 text-slate-500">by {selected.reviewer}</span>}{selected.comment && <span className="ml-2 text-slate-500">· “{selected.comment}”</span>}</p>
              )}
            </Card>
          )}
        </div>
      )}
    </div>
  )
}

function CheckBox({ ok, title, text, soft }) {
  const tone = ok ? 'bg-emerald-50 text-emerald-800 ring-emerald-200' : soft ? 'bg-slate-50 text-slate-600 ring-slate-200' : 'bg-amber-50 text-amber-800 ring-amber-200'
  return (
    <div className={`rounded-xl p-3 ring-1 ${tone}`}>
      <p className="flex items-center gap-1.5 text-sm font-semibold">{ok ? <CheckCircle2 className="h-4 w-4" /> : <TriangleAlert className="h-4 w-4" />}{title}</p>
      <p className="mt-0.5 text-xs">{text}</p>
    </div>
  )
}
