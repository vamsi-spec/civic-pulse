import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import {
  ArrowLeft, ArrowRightLeft, Building2, PauseCircle, Camera, CheckCircle2, Clock, Copy, FileSearch, Flag, MapPin, Phone, Repeat, ShieldAlert,
  TriangleAlert, User, UserPlus, RefreshCw, XCircle,
} from 'lucide-react'
import Card from '../../components/ui/Card'
import Badge from '../../components/ui/Badge'
import Skeleton from '../../components/ui/Skeleton'
import Modal from '../../components/ui/Modal'
import EmptyState from '../../components/ui/EmptyState'
import CityMap from '../../components/map/CityMap'
import PhotoCredit from '../../components/ui/PhotoCredit'
import { useData } from '../../hooks'
import { useAuth } from '../../context/AuthContext'
import { useToast } from '../../context/ToastContext'
import { assignComplaint, changeStatus, escalateComplaint, getComplaint, getConfig, getEvidence, getLookups, getRelated, getUsers, appNow, isLive, transferComplaint } from '../../services'
import NotesPanel from '../../components/workflow/NotesPanel'
import { fmtDateTime, fmtHours, priorityTone, statusTone, timeAgo, wardLabel } from '../../utils/format'
import SlaRiskCard from '../../components/ml/SlaRiskCard'

const NEXT = {
  Open: ['Assigned', 'On Hold'], Assigned: ['In Progress', 'On Hold'], 'In Progress': ['Resolved', 'On Hold'], 'On Hold': ['In Progress', 'Assigned'],
  Resolved: ['Closed', 'Reopened'], Reopened: ['In Progress'], Closed: ['Reopened'], Merged: [],
}
const LEVEL = { 1: 'ward officer', 2: 'department head', 3: 'commissioner' }
const COMPONENT_LABEL = { severity: 'Severity of issue type', overdue: 'Time past deadline', recurrence: 'Repeat after repair', population: 'Population density', reports: 'Number of related reports' }

export default function ComplaintDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const { user, role } = useAuth()
  const toast = useToast()
  const [version, setVersion] = useState(0)
  const refresh = () => setVersion((v) => v + 1)

  const { data: c, loading } = useData(() => getComplaint(id), [id, version])
  const lookups = useData(getLookups)
  const config = useData(getConfig)
  const related = useData(() => (c ? getRelated(c) : Promise.resolve(null)), [c?.id, version])
  const evidence = useData(async () => (await getEvidence()).filter((e) => e.complaintId === id), [id])
  const users = useData(getUsers)

  const [modal, setModal] = useState(null)
  const [form, setForm] = useState({ staff: '', status: '', note: '', category: '' })

  if (loading || !lookups.data || !config.data) return <div className="space-y-4"><Skeleton className="h-24" /><Skeleton className="h-96" /></div>
  if (!c) return <div className="card"><EmptyState icon={FileSearch} title={`Complaint ${id} not found`} text="Check the ID or go back to the list." action={<Link className="btn-primary" to="/app/complaints">Back to complaints</Link>} /></div>

  const cat = lookups.data.category[c.category]
  const dept = lookups.data.department[c.department]
  const weights = config.data.weights
  const canAct = ['officer', 'reviewer', 'admin'].includes(role.key) && c.status !== 'Merged'
  const staffOptions = (users.data ?? []).filter((u) => u.role === 'field' && u.department === c.department)
  const canTransfer = isLive && ['officer', 'admin'].includes(role.key) && c.isOpen
  const holdNoteMissing = form.status === 'On Hold' && form.note.trim().length < 5
  const dueMs = new Date(c.dueAt) - (c.resolvedAt ? new Date(c.resolvedAt) : appNow())

  const submit = async () => {
    if (modal === 'assign') {
      if (!form.staff) return
      await assignComplaint(c.id, form.staff, user.name)
      toast(`${c.id} assigned to ${form.staff}`)
    } else if (modal === 'status') {
      if (!form.status) return
      if (holdNoteMissing) return
      await changeStatus(c.id, form.status, user.name, form.note || `Status changed to ${form.status}`)
      toast(`${c.id} marked as ${form.status}`)
    } else if (modal === 'transfer') {
      if (!form.category || form.note.trim().length < 5) return
      try { await transferComplaint(c.id, form.category, form.note.trim()) } catch { return }
      toast(`${c.id} moved to ${lookups.data.category[form.category]?.name}`)
    } else if (modal === 'escalate') {
      await escalateComplaint(c.id, user.name, form.note)
      toast(`${c.id} escalated to ${dept.head} (${dept.name})`, 'info')
    }
    setModal(null)
    setForm({ staff: '', status: '', note: '', category: '' })
    refresh()
  }

  return (
    <div className="space-y-6">
      <button onClick={() => navigate(-1)} className="inline-flex items-center gap-1.5 text-sm text-slate-500 hover:text-navy-900"><ArrowLeft className="h-4 w-4" />Back</button>

      {/* Header */}
      <div className="card flex flex-col gap-4 p-5 md:flex-row md:items-center md:justify-between">
        <div className="flex items-start gap-4">
          <div className="grid h-12 w-12 shrink-0 place-items-center rounded-2xl" style={{ background: `${cat.color}1A`, color: cat.color }}>
            {c.safety ? <ShieldAlert className="h-6 w-6" /> : <TriangleAlert className="h-6 w-6" />}
          </div>
          <div>
            <p className="font-mono text-xs text-slate-500">{c.id}{c.groupId && <span className="ml-2">· group {c.groupId}</span>}</p>
            <h1 className="text-2xl font-bold text-navy-900">{cat.name}</h1>
            <div className="mt-2 flex flex-wrap gap-1.5">
              <Badge tone={statusTone(c.status)}>{c.status}</Badge>
              <Badge tone={priorityTone(c.priority)}>{c.priority} priority · {Math.round(c.priorityScore)}</Badge>
              {c.overdue && c.isOpen && <Badge tone="overdue"><Clock className="h-3 w-3" />Overdue</Badge>}
              {c.safety && <Badge tone="safety"><ShieldAlert className="h-3 w-3" />Public safety</Badge>}
              {c.escalationLevel > 0 ? <Badge tone="high"><Flag className="h-3 w-3" />Escalated · level {c.escalationLevel} ({LEVEL[c.escalationLevel]})</Badge>
                : c.escalated && <Badge tone="high"><Flag className="h-3 w-3" />Escalated</Badge>}
              {c.status === 'On Hold' && <Badge tone="medium"><PauseCircle className="h-3 w-3" />Clock paused</Badge>}
              {c.reopenCount > 0 && <Badge tone="overdue">Reopened {c.reopenCount}×</Badge>}
              {c.recurrenceOf && <Badge tone="medium"><Repeat className="h-3 w-3" />Repeat complaint</Badge>}
            </div>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          {canAct && (
            <>
              <button className="btn-outline py-2" onClick={() => setModal('assign')}><UserPlus className="h-4 w-4" />Assign</button>
              <button className="btn-primary py-2" onClick={() => setModal('status')} disabled={!NEXT[c.status]?.length}><RefreshCw className="h-4 w-4" />Update status</button>
              {canTransfer && <button className="btn-outline py-2" onClick={() => setModal('transfer')}><ArrowRightLeft className="h-4 w-4" />Transfer</button>}
              <button className="btn py-2 bg-rose-600 text-white hover:bg-rose-700" onClick={() => setModal('escalate')}><Flag className="h-4 w-4" />Escalate</button>
            </>
          )}
        </div>
      </div>

      <div className="grid gap-6 xl:grid-cols-3">
        {/* Left column */}
        <div className="space-y-6 xl:col-span-2">
          <Card title="Reported issue">
            <div className="grid gap-5 md:grid-cols-2">
              <div>
                <img src={c.photo} alt={`${cat.name} – citizen photo`} className="aspect-[4/3] w-full rounded-xl object-cover ring-1 ring-slate-200" />
                <PhotoCredit credit={c.photoCredit} className="mt-1" />
              </div>
              <div className="space-y-4">
                <p className="text-[15px] leading-relaxed text-slate-700">“{c.description}”</p>
                <dl className="space-y-2.5 text-sm">
                  <Row icon={User} label="Citizen">{c.citizen}</Row>
                  <Row icon={Phone} label="Contact">{c.phone} <span className="text-xs text-slate-400">(visible to staff only)</span></Row>
                  <Row icon={Camera} label="Source">{c.source}</Row>
                  <Row icon={Clock} label="Reported">{fmtDateTime(c.createdAt)} · {timeAgo(c.createdAt)}</Row>
                  <Row icon={Building2} label="Department">{dept.name}</Row>
                </dl>
              </div>
            </div>
          </Card>

          <Card title="Location" subtitle={c.address} bodyClass="p-3">
            <CityMap key={c.id} center={[c.lat, c.lng]} zoom={16} complaints={[c]} categoryColor={{ [c.category]: cat.color }} selectedComplaintId={c.id} showWards={false} showHotspots={false} height={280} />
            <p className="px-2 pt-3 text-xs text-slate-500"><MapPin className="mr-1 inline h-3.5 w-3.5" />{wardLabel(c.ward, c.wardName)} · {c.lat.toFixed(5)}, {c.lng.toFixed(5)}</p>
          </Card>

          <Card title="Status timeline" subtitle="Every change is recorded in the audit log">
            <ol className="relative ml-2 border-l-2 border-slate-100">
              {[...c.history].reverse().map((h, i) => (
                <li key={i} className="mb-5 ml-5 last:mb-0">
                  <span className={`absolute -left-[9px] mt-1 h-4 w-4 rounded-full ring-4 ring-white ${i === 0 ? 'bg-teal-500' : 'bg-slate-300'}`} />
                  <div className="flex flex-wrap items-center gap-2"><Badge tone={statusTone(h.status)}>{h.status}</Badge><span className="text-xs text-slate-500">{fmtDateTime(h.at)}</span></div>
                  <p className="mt-1 text-sm text-slate-700">{h.note}</p>
                  <p className="text-xs text-slate-400">by {h.by}</p>
                </li>
              ))}
            </ol>
          </Card>

          <NotesPanel complaintId={c.id} />
        </div>

        {/* Right column */}
        <div className="space-y-6">
          <Card title="Why this priority?" subtitle="Score = Σ weight × component (0–1), shown out of 100">
            <p className="mb-4 text-4xl font-bold text-navy-900">{Math.round(c.priorityScore)}<span className="text-base font-normal text-slate-400"> / 100</span></p>
            <div className="space-y-3">
              {Object.entries(weights).map(([k, w]) => {
                const v = c.priorityComponents[k] ?? 0
                return (
                  <div key={k}>
                    <div className="mb-1 flex justify-between text-xs"><span className="text-slate-600">{COMPONENT_LABEL[k]}</span><span className="font-semibold text-navy-900">+{Math.round(w * v * 100)}</span></div>
                    <div className="h-2 rounded-full bg-slate-100"><div className="h-2 rounded-full bg-teal-500" style={{ width: `${v * 100}%` }} /></div>
                    <p className="mt-0.5 text-[10px] text-slate-400">value {v.toFixed(2)} × weight {w}</p>
                  </div>
                )
              })}
            </div>
            {c.safety && <p className="mt-4 rounded-lg bg-red-50 px-3 py-2 text-xs text-red-700">Safety issues bypass the score and go to the urgent queue.</p>}
          </Card>

          {c.isOpen && <SlaRiskCard code={c.id} />}
          <Card title="Deadline (SLA)">
            <div className="flex items-center justify-between text-sm">
              <span className="text-slate-500">SLA for {cat.name}</span><span className="font-semibold text-navy-900">{cat.slaHours} h</span>
            </div>
            <div className="mt-2 flex items-center justify-between text-sm">
              <span className="text-slate-500">Due</span><span className="font-semibold text-navy-900">{fmtDateTime(c.dueAt)}</span>
            </div>
            {isLive && <p className="mt-1 text-[11px] text-slate-400">{c.safety ? 'Safety issue: the clock runs round the clock.' : 'Counted on working days; Sundays and holidays are skipped.'}</p>}
            {c.status === 'On Hold' && c.onHoldSince && <p className="mt-2 rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800">On hold since {fmtDateTime(c.onHoldSince)}. The deadline moves out by the time spent waiting when work resumes.</p>}
            {c.pausedHours > 0 && <p className="mt-2 text-xs text-slate-500">Deadline already extended by {fmtHours(c.pausedHours)} of waiting time.</p>}
            <div className={`mt-4 rounded-xl px-4 py-3 text-sm font-semibold ${dueMs < 0 ? 'bg-rose-50 text-rose-700' : 'bg-emerald-50 text-emerald-700'}`}>
              {c.resolvedAt
                ? dueMs < 0 ? `Resolved ${fmtHours(-dueMs / 36e5)} after the deadline` : `Resolved ${fmtHours(dueMs / 36e5)} before the deadline`
                : dueMs < 0 ? `Overdue by ${fmtHours(-dueMs / 36e5)}` : `${fmtHours(dueMs / 36e5)} left`}
            </div>
          </Card>

          {c.context && (
            <Card title="Context" subtitle="Conditions when the complaint was reported">
              <div className="grid grid-cols-2 gap-3 text-center">
                <div className="rounded-xl bg-sky-50 p-3"><p className="text-lg font-bold text-sky-800">{c.context.rainfallMm3Day} mm</p><p className="text-[11px] text-sky-700">rain in last 3 days</p></div>
                <div className="rounded-xl bg-sky-50 p-3"><p className="text-lg font-bold text-sky-800">{c.context.rainfallMmDay} mm</p><p className="text-[11px] text-sky-700">rain that day</p></div>
                <div className="rounded-xl bg-slate-50 p-3"><p className="text-lg font-bold text-navy-900">{(c.context.wardPopulation / 1000).toFixed(1)}k</p><p className="text-[11px] text-slate-500">ward population</p></div>
                <div className="rounded-xl bg-slate-50 p-3"><p className="text-lg font-bold text-navy-900">{c.context.wardDensity.toLocaleString('en-IN')}</p><p className="text-[11px] text-slate-500">people / km²</p></div>
              </div>
              {c.context.tempMaxC != null && <p className="mt-2 text-xs text-slate-500">Max temperature {c.context.tempMaxC} °C</p>}
            </Card>
          )}

          <Card title="Assignment">
            <dl className="space-y-2.5 text-sm">
              <Row icon={User} label="Field staff">{c.assignedTo ?? <span className="text-slate-400">Not assigned</span>}</Row>
              <Row icon={User} label="Ward officer">{c.officer ?? '—'}</Row>
              <Row icon={Building2} label="Department head">{dept.head}</Row>
              {c.escalationLevel > 0 && <Row icon={Flag} label="Escalated to">Level {c.escalationLevel} · {LEVEL[c.escalationLevel]}{c.escalatedAt ? ` · ${timeAgo(c.escalatedAt)}` : ''}</Row>}
              {c.rating && <Row icon={User} label="Citizen rating">{'★'.repeat(c.rating)}{'☆'.repeat(5 - c.rating)}{c.feedback ? ` – “${c.feedback}”` : ''}</Row>}
            </dl>
          </Card>

          <Card title="Related reports" subtitle="Duplicates and repeat complaints at this location">
            {!related.data ? <Skeleton className="h-20" /> : related.data.group.length + related.data.recurrence.length === 0 ? (
              <p className="text-sm text-slate-500">No related reports found.</p>
            ) : (
              <ul className="space-y-2">
                {related.data.group.map((r) => <RelatedItem key={r.id} r={r} icon={Copy} label="Same issue (grouped)" />)}
                {related.data.recurrence.map((r) => <RelatedItem key={r.id} r={r} icon={Repeat} label={r.recurrenceOf === c.id ? 'Reported again after closure' : 'Earlier repair at this spot'} />)}
              </ul>
            )}
          </Card>

          {evidence.data?.length > 0 && (
            <Card title="Repair evidence" subtitle={`Uploaded by ${evidence.data[0].staff}`}>
              {evidence.data.map((e) => (
                <div key={e.id}>
                  <div className="grid grid-cols-2 gap-2">
                    <div><img src={e.beforePhoto} alt="Before repair" className="aspect-[4/3] w-full rounded-lg object-cover ring-1 ring-slate-200" /><PhotoCredit credit={e.beforeCredit} className="mt-0.5" /></div>
                    <div><img src={e.afterPhoto} alt="After repair" className="aspect-[4/3] w-full rounded-lg object-cover ring-1 ring-slate-200" /><PhotoCredit credit={e.afterCredit} className="mt-0.5" /></div>
                  </div>
                  <ul className="mt-3 space-y-1 text-xs">
                    <Check ok={e.checks.locationOk}>Photo taken {e.distanceFromComplaintM} m from complaint location</Check>
                    <Check ok={e.checks.timeOrderOk}>After-photo taken after before-photo</Check>
                    <Check ok={e.checks.exifPresent}>Photo metadata (EXIF) present</Check>
                  </ul>
                  <p className="mt-3 text-xs text-slate-500">Review: <span className="font-semibold text-navy-900">{e.status}</span>{e.reviewer && ` by ${e.reviewer}`}</p>
                </div>
              ))}
            </Card>
          )}
        </div>
      </div>

      {/* Modals */}
      <Modal open={modal === 'assign'} title={`Assign ${c.id}`} onClose={() => setModal(null)}
        footer={<><button className="btn-ghost" onClick={() => setModal(null)}>Cancel</button><button className="btn-primary" onClick={submit} disabled={!form.staff}>Assign</button></>}>
        <label className="text-sm font-medium text-navy-900">Field staff · {dept.name}</label>
        <div className="mt-2 space-y-2">
          {staffOptions.map((u) => (
            <label key={u.id} className={`flex cursor-pointer items-center justify-between rounded-xl border p-3 ${form.staff === u.name ? 'border-teal-500 bg-teal-50' : 'border-slate-200'}`}>
              <span className="flex items-center gap-3"><input type="radio" name="staff" className="accent-teal-600" checked={form.staff === u.name} onChange={() => setForm((f) => ({ ...f, staff: u.name }))} /><span className="text-sm font-medium">{u.name}</span></span>
              <span className="text-xs text-slate-500">{u.phone}</span>
            </label>
          ))}
        </div>
      </Modal>

      <Modal open={modal === 'status'} title={`Update status · ${c.id}`} onClose={() => setModal(null)}
        footer={<><button className="btn-ghost" onClick={() => setModal(null)}>Cancel</button><button className="btn-primary" onClick={submit} disabled={!form.status || holdNoteMissing}>Save</button></>}>
        <p className="text-sm text-slate-500">Current status: <Badge tone={statusTone(c.status)}>{c.status}</Badge></p>
        <div className="mt-4 flex flex-wrap gap-2">
          {(NEXT[c.status] ?? []).map((s) => (
            <button key={s} onClick={() => setForm((f) => ({ ...f, status: s }))} className={`rounded-xl border px-4 py-2 text-sm font-semibold ${form.status === s ? 'border-teal-500 bg-teal-50 text-teal-800' : 'border-slate-200'}`}>
              {s === 'Reopened' ? <XCircle className="mr-1 inline h-4 w-4" /> : s === 'On Hold' ? <PauseCircle className="mr-1 inline h-4 w-4" /> : <CheckCircle2 className="mr-1 inline h-4 w-4" />}{s}
            </button>
          ))}
        </div>
        <textarea className="input mt-4 h-24" aria-label={form.status === 'On Hold' ? 'What is it waiting for?' : 'Note'} placeholder={form.status === 'On Hold' ? 'What is it waiting for? (required, the citizen sees this)' : 'Note (optional)'} value={form.note} onChange={(e) => setForm((f) => ({ ...f, note: e.target.value }))} />
      </Modal>

      <Modal open={modal === 'escalate'} title={`Escalate ${c.id}`} onClose={() => setModal(null)}
        footer={<><button className="btn-ghost" onClick={() => setModal(null)}>Cancel</button><button className="btn bg-rose-600 text-white hover:bg-rose-700" onClick={submit}>Escalate</button></>}>
        <p className="text-sm text-slate-600">This sets the priority to <strong>High</strong> and notifies <strong>{role.key === 'officer' || role.key === 'admin' ? `${dept.head}, head of ${dept.name} (level 2)` : 'the commissioner (level 3)'}</strong>. Overdue complaints also escalate on their own.</p>
        <textarea className="input mt-4 h-24" aria-label="Reason for escalation" placeholder="Reason for escalation" value={form.note} onChange={(e) => setForm((f) => ({ ...f, note: e.target.value }))} />
      </Modal>

      <Modal open={modal === 'transfer'} title={`Transfer ${c.id}`} onClose={() => setModal(null)}
        footer={<><button className="btn-ghost" onClick={() => setModal(null)}>Cancel</button><button className="btn-primary" onClick={submit} disabled={!form.category || form.note.trim().length < 5}>Transfer</button></>}>
        <p className="text-sm text-slate-600">Filed as <strong>{cat.name}</strong> ({dept.name}). If the new category belongs to another department, the field worker is taken off and the new department is notified.</p>
        <select className="input mt-4" aria-label="Correct category" value={form.category} onChange={(e) => setForm((f) => ({ ...f, category: e.target.value }))}>
          <option value="">Choose the correct category…</option>
          {Object.entries(lookups.data.category).filter(([code]) => code !== c.category).map(([code, x]) => (
            <option key={code} value={code}>{x.name} · {lookups.data.department[x.dept]?.name ?? x.dept}</option>
          ))}
        </select>
        <textarea className="input mt-3 h-20" aria-label="Reason for the transfer" placeholder="Reason (required)" value={form.note} onChange={(e) => setForm((f) => ({ ...f, note: e.target.value }))} />
      </Modal>
    </div>
  )
}

function Row({ icon: Icon, label, children }) {
  return (
    <div className="flex items-start gap-2.5">
      <Icon className="mt-0.5 h-4 w-4 shrink-0 text-slate-400" />
      <div><dt className="text-xs text-slate-500">{label}</dt><dd className="text-slate-800">{children}</dd></div>
    </div>
  )
}

function RelatedItem({ r, icon: Icon, label }) {
  return (
    <li>
      <Link to={`/app/complaints/${r.id}`} className="flex items-center justify-between gap-3 rounded-xl border border-slate-100 p-3 hover:bg-slate-50">
        <span className="flex items-center gap-2.5"><Icon className="h-4 w-4 text-violet-600" /><span><span className="block font-mono text-xs text-navy-900">{r.id}</span><span className="block text-[11px] text-slate-500">{label} · {timeAgo(r.createdAt)}</span></span></span>
        <Badge tone={statusTone(r.status)}>{r.status}</Badge>
      </Link>
    </li>
  )
}

function Check({ ok, children }) {
  return (
    <li className={`flex items-center gap-1.5 ${ok ? 'text-emerald-700' : 'text-amber-700'}`}>
      {ok ? <CheckCircle2 className="h-3.5 w-3.5" /> : <TriangleAlert className="h-3.5 w-3.5" />}{children}
    </li>
  )
}
