import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Clock, FileSearch, MapPin, Search, Building2 } from 'lucide-react'
import PageHeader from '../../components/ui/PageHeader'
import Card from '../../components/ui/Card'
import Badge from '../../components/ui/Badge'
import Skeleton from '../../components/ui/Skeleton'
import EmptyState from '../../components/ui/EmptyState'
import ProgressTracker from '../../components/ui/ProgressTracker'
import { useData } from '../../hooks'
import { useAuth } from '../../context/AuthContext'
import CitizenFeedback from '../../components/workflow/CitizenFeedback'
import NotesPanel from '../../components/workflow/NotesPanel'
import { getComplaint, getLookups } from '../../services'
import { fmtDateTime, statusLabel, statusTone, wardLabel } from '../../utils/format'
import { useLang } from '../../i18n'

export default function TrackComplaint() {
  const { t } = useLang()
  const [params, setParams] = useSearchParams()
  const id = params.get('id') ?? ''
  const [q, setQ] = useState(id)
  useEffect(() => setQ(id), [id])

  const { role } = useAuth()
  const [version, setVersion] = useState(0)
  const { data: c, loading } = useData(() => (id ? getComplaint(id) : Promise.resolve(null)), [id, version])
  const lookups = useData(getLookups)

  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader title={t('Track a Complaint')} subtitle={t('Enter the complaint ID you received when you reported the issue.')} icon={FileSearch} />
      <form className="card flex gap-2 p-3" onSubmit={(e) => { e.preventDefault(); if (q.trim()) setParams({ id: q.trim().toUpperCase() }) }}>
        <label className="relative flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input className="input pl-9 font-mono uppercase" placeholder="CP-AP-00125" value={q} onChange={(e) => setQ(e.target.value)} aria-label={t('Complaint ID')} />
        </label>
        <button className="btn-primary" type="submit">{t('Track')}</button>
      </form>
      <p className="mt-2 text-xs text-slate-400">{t('Try a sample ID:')} <button className="font-mono text-teal-700 hover:underline" onClick={() => setParams({ id: 'CP-AP-00125' })}>CP-AP-00125</button></p>

      <div className="mt-6">
        {!id ? null : loading || !lookups.data ? <Skeleton className="h-96" /> : !c ? (
          <div className="card"><EmptyState icon={FileSearch} title={t('No complaint found')} text={t("We couldn't find {id}. Check the ID and try again.", { id })} /></div>
        ) : (
          <div className="space-y-6">
            <Card>
              <div className="flex flex-col gap-5 sm:flex-row">
                <img src={c.photo} alt="" className="h-32 w-full shrink-0 rounded-xl object-cover sm:w-44" />
                <div className="flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-sm font-semibold text-navy-900">{c.id}</span>
                    <Badge tone={statusTone(c.status)}>{statusLabel(c.status)}</Badge>
                  </div>
                  <h2 className="mt-1 text-lg font-semibold text-navy-900">{t(lookups.data.category[c.category].name)}</h2>
                  <p className="text-sm text-slate-600">{c.description}</p>
                  <div className="mt-3 grid gap-1.5 text-xs text-slate-500 sm:grid-cols-2">
                    <span className="flex items-center gap-1.5"><MapPin className="h-3.5 w-3.5" />{wardLabel(c.ward, c.wardName)}</span>
                    <span className="flex items-center gap-1.5"><Building2 className="h-3.5 w-3.5" />{t(lookups.data.department[c.department].name)}</span>
                    <span className="flex items-center gap-1.5"><Clock className="h-3.5 w-3.5" />{t('Reported')} {fmtDateTime(c.createdAt)}</span>
                    <span className="flex items-center gap-1.5"><Clock className="h-3.5 w-3.5" />{t('Target')} {fmtDateTime(c.dueAt)}</span>
                  </div>
                </div>
              </div>
              <div className="mt-6"><ProgressTracker status={c.status} /></div>
              {c.status === 'On Hold' && <p className="mt-4 rounded-xl bg-amber-50 px-4 py-3 text-sm text-amber-800">{t('Your complaint is waiting for some information. See the latest update below; the deadline is paused until work resumes.')}</p>}
              {c.escalationLevel >= 2 && c.isOpen && <p className="mt-4 rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-800">{t(c.escalationLevel === 3 ? 'This complaint is past its deadline and has been raised to the Municipal Commissioner.' : 'This complaint is past its deadline and has been raised to the department head.')}</p>}
              {c.status === 'Merged' && <p className="mt-4 rounded-xl bg-violet-50 px-4 py-3 text-sm text-violet-800">{t('Other residents reported the same problem, so this complaint was grouped with {id}. Work on that complaint resolves yours too.', { id: c.duplicateOf })}</p>}
            </Card>

            {role.key === 'citizen' && c.citizen !== 'Citizen (name hidden)' && (
              <>
                <CitizenFeedback complaint={c} onChange={() => setVersion((v) => v + 1)} />
                {c.status !== 'Merged' && <NotesPanel complaintId={c.id} citizen />}
              </>
            )}

            <Card title={t('Updates')}>
              <ol className="relative ml-2 border-l-2 border-slate-100">
                {[...c.history].reverse().map((h, i) => (
                  <li key={i} className="mb-5 ml-5 last:mb-0">
                    <span className={`absolute -left-[9px] mt-1 h-4 w-4 rounded-full ring-4 ring-white ${i === 0 ? 'bg-teal-500' : 'bg-slate-300'}`} />
                    <p className="text-sm font-semibold text-navy-900">{statusLabel(h.status)}</p>
                    <p className="text-sm text-slate-600">{h.note}</p>
                    <p className="text-xs text-slate-400">{fmtDateTime(h.at)}</p>
                  </li>
                ))}
              </ol>
            </Card>
          </div>
        )}
      </div>
    </div>
  )
}
