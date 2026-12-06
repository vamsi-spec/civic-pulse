import { useEffect, useRef, useState } from 'react'
import { ArrowLeft, Briefcase, Camera, CheckCircle2, Clock, CloudOff, Crosshair, Download, MapPin, Navigation, Play, ShieldAlert, TriangleAlert } from 'lucide-react'
import PageHeader from '../../components/ui/PageHeader'
import Card from '../../components/ui/Card'
import Badge from '../../components/ui/Badge'
import Skeleton from '../../components/ui/Skeleton'
import EmptyState from '../../components/ui/EmptyState'
import CityMap from '../../components/map/CityMap'
import { useData } from '../../hooks'
import { useAuth } from '../../context/AuthContext'
import { useToast } from '../../context/ToastContext'
import { addEvidence, canInstall, changeStatus, demoNow, getCitizenComplaints, getComplaints, getLookups, installApp, isLive, isProduction, listQueue, onInstallChange, onQueueChange, sendOrQueue } from '../../services'
import { fmtDateTime, fmtHours, statusLabel, statusTone, timeAgo } from '../../utils/format'
import { distanceM, resizeImage } from '../../utils/image'
import { useLang } from '../../i18n'

const ACTIVE = ['Assigned', 'In Progress', 'On Hold', 'Reopened']

export default function MyJobs() {
  const { user } = useAuth()
  const { t } = useLang()
  const [version, setVersion] = useState(0)
  const [openJob, setOpenJob] = useState(null)
  // live: only this worker's jobs come from the server (phase P6); demo: filtered from the sample list
  const jobs = useData(() => (isLive ? getCitizenComplaints() : getComplaints({}, { key: 'dueAt', dir: 'asc' })), [version])
  const lookups = useData(getLookups)
  // Work saved on this phone while offline: show it as done straight away, with a "waiting to upload" mark
  const [queue, setQueue] = useState([])
  useEffect(() => {
    listQueue().then(setQueue)
    const stop = onQueueChange(setQueue)
    const synced = () => setVersion((v) => v + 1)
    window.addEventListener('civicpulse:synced', synced)
    return () => { stop(); window.removeEventListener('civicpulse:synced', synced) }
  }, [])

  if (!jobs.data || !lookups.data) return <Skeleton className="h-[600px]" />
  const withPending = (c) => {
    const saved = queue.filter((q) => q.complaintId === c.id)
    if (!saved.length) return c
    const status = saved.some((q) => q.kind === 'evidence') ? 'Resolved' : saved.filter((q) => q.kind === 'status').at(-1)?.body.status
    return { ...c, status: status ?? c.status, pending: saved.length }
  }
  const mine = jobs.data.filter((c) => c.assignedTo === user.name).map(withPending)
  const active = mine.filter((c) => ACTIVE.includes(c.status)).sort((a, b) => (b.safety - a.safety) || new Date(a.dueAt) - new Date(b.dueAt))
  const done = mine.filter((c) => c.status === 'Resolved' || (c.status === 'Closed' && demoNow() - new Date(c.resolvedAt) < 14 * 864e5))
  const colors = Object.fromEntries(lookups.data.categories.map((c) => [c.id, c.color]))

  if (openJob) {
    const job = mine.find((c) => c.id === openJob)
    return <JobDetail job={job} cat={lookups.data.category[job.category]} onBack={() => setOpenJob(null)} onChange={() => setVersion((v) => v + 1)} />
  }

  return (
    <div className="space-y-6">
      <PageHeader title={t('My Jobs')} subtitle={t('{n} active jobs, {late} past their deadline', { n: active.length, late: active.filter((c) => c.overdue).length })} icon={Briefcase} actions={<InstallButton />} />

      <div className="grid gap-6 xl:grid-cols-[1fr_440px]">
        <div className="space-y-3">
          {active.length === 0 ? <div className="card"><EmptyState icon={CheckCircle2} title={t('No active jobs')} text={t('New assignments will appear here.')} /></div> : active.map((c) => {
            const cat = lookups.data.category[c.category]
            return (
              <button key={c.id} onClick={() => setOpenJob(c.id)} className={`card flex w-full gap-4 p-4 text-left transition-colors hover:border-slate-400 ${c.safety ? 'border-red-200 bg-red-50/40' : ''}`}>
                <img src={c.photo} alt="" className="h-20 w-24 shrink-0 rounded-xl object-cover" />
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="font-mono text-[11px] text-slate-500">{c.id}</span>
                    <Badge tone={statusTone(c.status)}>{statusLabel(c.status)}</Badge>
                    {c.safety && <Badge tone="safety"><ShieldAlert className="h-3 w-3" />{t('Urgent')}</Badge>}
                    {c.pending > 0 && <Badge tone="medium"><CloudOff className="h-3 w-3" />{t('Saved on phone')}</Badge>}
                  </div>
                  <p className="mt-0.5 font-semibold text-navy-900">{t(cat.name)}</p>
                  <p className="truncate text-sm text-slate-500">{c.description}</p>
                  <div className="mt-1 flex flex-wrap gap-x-3 text-xs">
                    <span className="flex items-center gap-1 text-slate-500"><MapPin className="h-3 w-3" />{c.wardName}</span>
                    <span className={`flex items-center gap-1 ${c.overdue ? 'font-semibold text-rose-600' : 'text-slate-500'}`}><Clock className="h-3 w-3" />{c.overdue ? t('overdue · due {when}', { when: timeAgo(c.dueAt) }) : t('due {when}', { when: fmtDateTime(c.dueAt) })}</span>
                  </div>
                </div>
              </button>
            )
          })}
          {done.length > 0 && (
            <Card title={t('Recently completed')} subtitle={t('Waiting for, or passed, supervisor review')} bodyClass="p-0">
              <ul className="divide-y divide-slate-100">
                {done.slice(0, 8).map((c) => (
                  <li key={c.id} className="flex items-center justify-between px-5 py-3 text-sm">
                    <span><span className="font-mono text-xs text-slate-500">{c.id}</span> · {t(lookups.data.category[c.category].name)}</span>
                    {c.pending > 0 ? <Badge tone="medium"><CloudOff className="h-3 w-3" />{t('Waiting to upload')}</Badge>
                      : <Badge tone={c.status === 'Closed' ? 'resolved' : 'progress'}>{t(c.status === 'Closed' ? 'Verified' : 'In review')}</Badge>}
                  </li>
                ))}
              </ul>
            </Card>
          )}
        </div>
        <Card title={t('Job locations')} bodyClass="p-3">
          <CityMap complaints={active} categoryColor={colors} showWards={false} showHotspots={false} onComplaintClick={(c) => setOpenJob(c.id)} height={480} />
        </Card>
      </div>
    </div>
  )
}

function JobDetail({ job, cat, onBack, onChange }) {
  const { t } = useLang()
  const { user } = useAuth()
  const toast = useToast()
  const beforeRef = useRef(null)
  const afterRef = useRef(null)
  const [photos, setPhotos] = useState({ before: null, after: null })
  const [gps, setGps] = useState(null)
  const [notes, setNotes] = useState('')
  const [busy, setBusy] = useState(false)

  const take = (kind) => async (e) => {
    const file = e.target.files?.[0]
    if (!file) return
    const url = await resizeImage(file)
    // keep the original file too: in live mode the server reads its camera time and GPS
    setPhotos((p) => ({ ...p, [kind]: { url, at: demoNow().toISOString(), file } }))
    if (!gps) locate()
  }

  const locate = () => {
    // Production: a real location is required. Elsewhere (testing away from the city) a point next to the job is used.
    const fallback = () => (isProduction
      ? toast(t('Location is needed to submit evidence. Turn on location (GPS) and try again.'), 'error')
      : setGps({ point: [job.lat + 0.00012, job.lng + 0.0001], test: true }))
    if (!navigator.geolocation) return fallback()
    navigator.geolocation.getCurrentPosition(
      (p) => {
        const pt = [p.coords.latitude, p.coords.longitude]
        // Far outside Visakhapatnam (e.g. testing at home): see fallback above.
        if (distanceM(pt, [job.lat, job.lng]) > 20000) fallback()
        else setGps({ point: pt, test: false })
      },
      fallback,
      { timeout: 6000 },
    )
  }

  const saved = (queued, done) => toast(queued ? t('No network: {id} is saved on this phone and will be sent automatically', { id: job.id }) : done, queued ? 'info' : undefined)
  const failed = (err) => window.dispatchEvent(new CustomEvent('civicpulse:error', { detail: err.message }))

  const start = async () => {
    if (isLive) {
      try {
        const { queued } = await sendOrQueue('status', job.id, { body: { status: 'In Progress', note: 'Work started on site' } })
        saved(queued, t('{id} started', { id: job.id }))
      } catch (err) { failed(err); return }
    } else {
      await changeStatus(job.id, 'In Progress', user.name, 'Work started on site')
      toast(`${job.id} started`)
    }
    onChange()
  }

  const submit = async () => {
    setBusy(true)
    const dist = Math.round(distanceM(gps.point, [job.lat, job.lng]))
    if (isLive) { // the server reads camera time and GPS from the original files; offline, they wait on the phone
      try {
        const blob = async (p) => p.file ?? await (await fetch(p.url)).blob()
        const { queued } = await sendOrQueue('evidence', job.id, {
          fields: { complaint: job.id, before_at: photos.before.at, after_at: photos.after.at, gps_lat: String(gps.point[0]), gps_lng: String(gps.point[1]), notes: notes || 'Work completed' },
          files: { before_photo: await blob(photos.before), after_photo: await blob(photos.after) },
        })
        saved(queued, t('{id} submitted for supervisor review', { id: job.id }))
      } catch (err) { setBusy(false); failed(err); return }
      setBusy(false)
      onChange()
      onBack()
      return
    }
    try {
      await addEvidence({
        complaintId: job.id, category: job.category, ward: job.ward, wardName: job.wardName, staff: user.name,
        beforePhoto: photos.before.url, afterPhoto: photos.after.url, beforeAt: photos.before.at, afterAt: photos.after.at,
        beforeFile: photos.before.file, afterFile: photos.after.file,
        gps: gps.point, distanceFromComplaintM: dist,
        checks: { locationOk: dist <= 100, timeOrderOk: photos.after.at > photos.before.at, exifPresent: false },
        notes: notes || 'Work completed',
      })
      // live mode: the server marks the job Resolved when it accepts the evidence
      if (!isLive) await changeStatus(job.id, 'Resolved', user.name, `Work completed, evidence uploaded${notes ? ` – ${notes}` : ''}`)
    } catch {
      setBusy(false) // the error banner explains what went wrong
      return
    }
    setBusy(false)
    toast(`${job.id} submitted for supervisor review`)
    onChange()
    onBack()
  }

  const ready = photos.before && photos.after && gps
  const dist = gps ? Math.round(distanceM(gps.point, [job.lat, job.lng])) : null

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <button onClick={onBack} className="inline-flex items-center gap-1.5 text-sm text-slate-500 hover:text-navy-900"><ArrowLeft className="h-4 w-4" />{t('My Jobs')}</button>
      <Card>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <p className="font-mono text-xs text-slate-500">{job.id}</p>
            <h1 className="text-2xl font-bold text-navy-900">{t(cat.name)}</h1>
            <p className="mt-1 text-sm text-slate-600">{job.description}</p>
            <p className="mt-1 flex items-center gap-1 text-xs text-slate-500"><MapPin className="h-3.5 w-3.5" />{job.address}</p>
          </div>
          <div className="flex flex-col items-end gap-2">
            <Badge tone={statusTone(job.status)}>{statusLabel(job.status)}</Badge>
            <span className={`text-xs font-semibold ${job.overdue ? 'text-rose-600' : 'text-slate-500'}`}>{job.overdue ? t('Past deadline') : t('{h} left', { h: fmtHours((new Date(job.dueAt) - demoNow()) / 36e5) })}</span>
          </div>
        </div>
        <div className="mt-4 flex flex-wrap gap-2">
          <a className="btn-outline py-2" target="_blank" rel="noreferrer" href={`https://www.google.com/maps/dir/?api=1&destination=${job.lat},${job.lng}`}><Navigation className="h-4 w-4" />{t('Directions')}</a>
          {job.status === 'Assigned' && <button className="btn-primary py-2" onClick={start}><Play className="h-4 w-4" />{t('Start work')}</button>}
        </div>
      </Card>

      {job.status !== 'Assigned' && (
        <Card title={t('Repair evidence')} subtitle={t('Take a photo before and after the repair. Time and location are recorded automatically.')}>
          <div className="grid gap-4 sm:grid-cols-2">
            {[['before', 'Before repair', beforeRef], ['after', 'After repair', afterRef]].map(([k, label, ref]) => (
              <div key={k}>
                <p className="mb-1.5 text-sm font-semibold text-navy-900">{t(label)}</p>
                <input ref={ref} type="file" accept="image/*" capture="environment" className="hidden" onChange={take(k)} />
                {photos[k] ? (
                  <button onClick={() => ref.current?.click()} className="block w-full">
                    <img src={photos[k].url} alt={t(label)} className="aspect-[4/3] w-full rounded-xl object-cover" />
                    <p className="mt-1 text-[11px] text-slate-500">{t('Taken {when} · tap to retake', { when: fmtDateTime(photos[k].at) })}</p>
                  </button>
                ) : (
                  <button onClick={() => ref.current?.click()} disabled={k === 'after' && !photos.before} className="flex aspect-[4/3] w-full flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed border-slate-300 text-slate-500 hover:border-teal-400 hover:bg-teal-50/40 disabled:opacity-40">
                    <Camera className="h-8 w-8" /><span className="text-sm font-medium">{t(k === 'after' && !photos.before ? 'Add before-photo first' : 'Take photo')}</span>
                  </button>
                )}
              </div>
            ))}
          </div>

          <div className="mt-4 rounded-xl bg-slate-50 px-4 py-3 text-sm">
            {!gps ? (
              <button className="btn-ghost px-0 py-0 text-sm" onClick={locate}><Crosshair className="h-4 w-4" />{t('Capture location')}</button>
            ) : (
              <span className={dist <= 100 ? 'text-emerald-700' : 'text-amber-700'}>
                {dist <= 100 ? <CheckCircle2 className="mr-1 inline h-4 w-4" /> : <TriangleAlert className="mr-1 inline h-4 w-4" />}
                {t('Location')} {gps.point[0].toFixed(5)}, {gps.point[1].toFixed(5)} · {t('{m} m from the complaint', { m: dist })}{gps.test && ` (${t('test location')})`}
              </span>
            )}
          </div>

          <textarea className="input mt-4 h-20" aria-label={t('Work notes')} placeholder={t('Work notes, e.g. silt removed, flow restored')} value={notes} onChange={(e) => setNotes(e.target.value)} />
          <button className="btn-teal mt-4 w-full py-3" disabled={!ready || busy} onClick={submit}><CheckCircle2 className="h-4 w-4" />{t(busy ? 'Submitting…' : 'Mark resolved & send for review')}</button>
          {!ready && <p className="mt-2 text-center text-xs text-slate-400">{t('Both photos and a location are needed.')}</p>}
        </Card>
      )}

      {job.status === 'Assigned' && <p className="text-center text-sm text-slate-500">{t('Press Start work when you arrive on site to upload evidence.')}</p>}
    </div>
  )
}

function InstallButton() {
  const { t } = useLang()
  const [available, setAvailable] = useState(canInstall)
  useEffect(() => { const stop = onInstallChange(setAvailable); return () => { stop() } }, [])
  if (!available) return null
  return <button className="btn-outline py-2" onClick={installApp}><Download className="h-4 w-4" />{t('Install app')}</button>
}
