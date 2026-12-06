import { Link } from 'react-router-dom'
import { AlertTriangle, CheckCircle2, ClipboardList, Clock, ShieldAlert } from 'lucide-react'
import StatCard from '../../components/ui/StatCard'
import Skeleton from '../../components/ui/Skeleton'
import { useData } from '../../hooks'
import { getKpis } from '../../services'
import { fmtNum, fmtHours } from '../../utils/format'
import { useAuth } from '../../context/AuthContext'
import Badge from '../../components/ui/Badge'
import { t, useLang } from '../../i18n'

const greeting = () => {
  const h = new Date().getHours()
  return t(h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening')
}

export default function RoleHome() {
  const { role, user } = useAuth()
  useLang() // render again when the language changes
  const items = role.menu.flatMap((g) => g.items).filter((i) => i.path !== 'home')

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 border-b border-line pb-5 md:flex-row md:items-end md:justify-between">
        <div>
          <p className="text-sm text-muted">{t(role.label)}</p>
          <h1 className="mt-0.5 text-[1.75rem] font-bold text-navy-900">{greeting()}, {user.name.split(' ').slice(-1)[0]}</h1>
          <p className="mt-1 text-muted">{t(role.blurb)}</p>
        </div>
        <Link to={`/app/${items[0].path}`} className="btn-primary self-start md:self-auto">{t('Go to {page}', { page: t(items[0].label) })}</Link>
      </div>

      <div className="flex items-center justify-between">
        <h2 className="text-lg font-semibold text-navy-900">{t('City snapshot, last 30 days')}</h2>
      </div>
      <Snapshot />

      <h2 className="text-lg font-semibold text-navy-900">{t('Your tools')}</h2>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {items.map(({ path, label, icon: Icon, desc, phase }) => (
          <Link key={path} to={`/app/${path}`} className="card group flex gap-3 p-4 transition-colors hover:border-slate-400">
            <Icon className="mt-0.5 h-5 w-5 shrink-0 text-teal-600" />
            <span>
              <span className="flex items-center gap-2 font-semibold text-navy-900 group-hover:text-teal-700">{t(label)}{phase > 1 && <Badge tone="neutral">Phase {phase}</Badge>}</span>
              <span className="mt-0.5 block text-sm text-muted">{t(desc)}</span>
            </span>
          </Link>
        ))}
      </div>
    </div>
  )
}

function Snapshot() {
  const { data: k, loading, error } = useData(() => getKpis({ days: 30 }))
  useLang()
  if (error) return <div className="card p-4 text-sm text-rose-600">{error.message}</div>
  if (loading) return <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-[88px]" />)}</div>
  return (
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      <StatCard label={t('Complaints received')} value={fmtNum(k.total)} icon={ClipboardList} tone="navy" hint={t('in the last 30 days')} />
      <StatCard label={t('Resolved')} value={fmtNum(k.resolved)} icon={CheckCircle2} tone="green" hint={t('median {h} to resolve', { h: fmtHours(k.medianResolutionHours) })} />
      <StatCard label={t('Open & overdue')} value={fmtNum(k.overdueOpen)} icon={Clock} tone="amber" hint={t('of {n} open', { n: fmtNum(k.open) })} />
      <StatCard label={t('Open safety hazards')} value={fmtNum(k.safetyOpen)} icon={k.safetyOpen ? ShieldAlert : AlertTriangle} tone="red" hint={t('need urgent review')} />
    </div>
  )
}
