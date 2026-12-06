import { Link } from 'react-router-dom'
import { ClipboardList, FilePlus2, MapPin } from 'lucide-react'
import PageHeader from '../../components/ui/PageHeader'
import Badge from '../../components/ui/Badge'
import Skeleton from '../../components/ui/Skeleton'
import EmptyState from '../../components/ui/EmptyState'
import ProgressTracker from '../../components/ui/ProgressTracker'
import { useData } from '../../hooks'
import { useAuth } from '../../context/AuthContext'
import { getCitizenComplaints, getLookups } from '../../services'
import { statusLabel, statusTone, timeAgo } from '../../utils/format'
import { useLang } from '../../i18n'

export default function MyComplaints() {
  const { user } = useAuth()
  const { t } = useLang()
  const { data, loading } = useData(() => getCitizenComplaints(user.name), [user.name])
  const lookups = useData(getLookups)
  const list = (data ?? []).slice().sort((a, b) => new Date(b.createdAt) - new Date(a.createdAt))
  const open = list.filter((c) => c.isOpen).length

  return (
    <div className="mx-auto max-w-4xl">
      <PageHeader title={t('My Complaints')} subtitle={data ? t('{n} complaints, {open} still in progress', { n: list.length, open }) : t('Loading…')} icon={ClipboardList}
        actions={<Link to="/app/report" className="btn-teal"><FilePlus2 className="h-4 w-4" />{t('Report new issue')}</Link>} />
      {loading || !lookups.data ? <div className="space-y-4">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-40" />)}</div> : list.length === 0 ? (
        <div className="card"><EmptyState title={t('No complaints yet')} text={t('When you report an issue, it will appear here with its progress.')} action={<Link to="/app/report" className="btn-primary">{t('Report an issue')}</Link>} /></div>
      ) : (
        <div className="space-y-4">
          {list.map((c) => {
            const cat = lookups.data.category[c.category]
            return (
              <div key={c.id} className="card p-5">
                <div className="flex flex-col gap-4 sm:flex-row">
                  <img src={c.photo} alt="" className="h-24 w-full shrink-0 rounded-xl object-cover sm:w-32" />
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-xs text-slate-500">{c.id}</span>
                      <Badge tone={statusTone(c.status)}>{statusLabel(c.status)}</Badge>
                      {c.isNew && <Badge tone="teal">{t('Just submitted')}</Badge>}
                      {['Resolved', 'Closed'].includes(c.status) && c.reopenUntil && !c.rating && <Badge tone="medium">{t('Please rate the work')}</Badge>}
                      {c.rating && <Badge tone="resolved">{t('Rated {n}/5', { n: c.rating })}</Badge>}
                    </div>
                    <h3 className="mt-1 font-semibold text-navy-900">{t(cat.name)}</h3>
                    <p className="truncate text-sm text-slate-500">{c.description}</p>
                    <p className="mt-1 flex items-center gap-1 text-xs text-slate-400"><MapPin className="h-3 w-3" />{c.wardName} · {t('reported')} {timeAgo(c.createdAt)}</p>
                  </div>
                  <Link to={`/app/track?id=${c.id}`} className="btn-outline h-fit self-start py-2">{t('View progress')}</Link>
                </div>
                <div className="mt-5"><ProgressTracker status={c.status} /></div>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
