import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Bell, CalendarDays, ChevronDown, Clock, LogOut, MapPinned, Menu, Repeat2, RotateCcw, ShieldAlert, UserCog } from 'lucide-react'
import { useAuth } from '../../context/AuthContext'
import { allowedPaths, roleList } from '../../config/roles'
import { DATE_RANGES, useFilters } from '../../context/FilterContext'
import { useData } from '../../hooks'
import { getAlerts, getCitizenComplaints, getNotifications, getWards, isProduction, markNotificationsRead, resetDemo } from '../../services'
import { timeAgo, wardLabel } from '../../utils/format'
import { useLang } from '../../i18n'
import LanguageSwitch from '../../i18n/LanguageSwitch'

// Close a dropdown when clicking anywhere outside it
function useOutside(ref, onClose) {
  useEffect(() => {
    const close = (e) => ref.current && !ref.current.contains(e.target) && onClose()
    document.addEventListener('mousedown', close)
    return () => document.removeEventListener('mousedown', close)
  }, [ref, onClose])
}

export default function Topbar({ onMenu }) {
  const { user, role, login, logout, isLive } = useAuth()
  const navigate = useNavigate()
  const { t } = useLang()
  const [menuOpen, setMenuOpen] = useState(false)
  const [bellOpen, setBellOpen] = useState(false)
  const menuRef = useRef(null)
  const bellRef = useRef(null)
  useOutside(menuRef, () => setMenuOpen(false))
  useOutside(bellRef, () => setBellOpen(false))

  const { ward, setWard, days, setDays } = useFilters()
  const { data: wards } = useData(getWards)
  // Live: the server's notifications, checked every minute. Demo: built from the sample data.
  const [tick, setTick] = useState(0)
  const [cleared, setCleared] = useState(false)
  useEffect(() => {
    if (!isLive) return undefined
    const t = setInterval(() => setTick((x) => x + 1), 60000)
    return () => clearInterval(t)
  }, [isLive])
  const notes = useData(() => (isLive ? loadServerNotifications() : loadNotifications(role.key, user.name)), [role.key, bellOpen, tick])
  useEffect(() => setCleared(false), [tick])
  const toggleBell = () => {
    setBellOpen((o) => {
      if (!o && isLive && unread > 0) markNotificationsRead().then(() => setCleared(true)).catch(() => {})
      return !o
    })
  }

  // Live mode: switching role means signing in as that role's account
  const switchRole = (key) => {
    setMenuOpen(false)
    if (isLive) { logout(); navigate(`/login?role=${key}`); return }
    login(key); navigate('/app/home')
  }
  const reset = () => { resetDemo(); window.location.assign('/app/home') }
  const showFilters = role.key !== 'citizen'
  const items = notes.data?.items ?? []
  const unread = cleared ? 0 : notes.data?.unread ?? 0

  const openNote = (n) => {
    setBellOpen(false)
    if (n.link) navigate(n.link)
    else if (isLive && n.complaintId) navigate(role.key === 'citizen' ? `/app/track?id=${n.complaintId}` : `/app/complaints/${n.complaintId}`)
    else if (role.key === 'citizen') navigate(`/app/track?id=${n.id}`)
    else if (allowedPaths(role.key).has('alerts')) navigate('/app/alerts')
    else if (n.complaintId) navigate(`/app/complaints/${n.complaintId}`)
  }

  return (
    <header className="sticky top-0 z-20 flex h-16 items-center gap-3 border-b border-slate-200 bg-white/90 px-4 backdrop-blur md:px-6">
      <button className="btn-ghost px-2 lg:hidden" onClick={onMenu} aria-label={t('Open menu')}>
        <Menu className="h-5 w-5" />
      </button>

      {showFilters && (
        <div className="hidden md:flex items-center gap-2">
          <label className="relative">
            <MapPinned className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <select className="input w-52 pl-9 py-2" value={ward} onChange={(e) => setWard(e.target.value)} aria-label="Ward filter">
              <option value="all">{t('All Wards')}</option>
              {(wards ?? []).map((w) => <option key={w.id} value={w.id}>{wardLabel(w.number, w.name)}</option>)}
            </select>
          </label>
          <label className="relative">
            <CalendarDays className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <select className="input w-44 pl-9 py-2" value={days} onChange={(e) => setDays(Number(e.target.value))} aria-label="Date range">
              {DATE_RANGES.map((r) => <option key={r.days} value={r.days}>{r.label}</option>)}
            </select>
          </label>
        </div>
      )}

      <div className="ml-auto flex items-center gap-2">
        <LanguageSwitch />
        <div className="relative" ref={bellRef}>
          <button className="relative btn-ghost px-2.5" aria-label={t('Notifications')} onClick={toggleBell}>
            <Bell className="h-5 w-5" />
            {unread > 0 && <span className="absolute right-1.5 top-1.5 grid h-4 min-w-4 place-items-center rounded-full bg-rose-500 px-1 text-[10px] font-bold text-white">{unread > 99 ? '99+' : unread}</span>}
          </button>
          {bellOpen && (
            <div className="absolute right-0 mt-2 max-h-[70vh] w-80 overflow-y-auto card p-2 shadow-lg">
              <p className="px-3 pb-1 pt-2 text-[11px] font-semibold text-slate-400">{t(isLive ? 'Notifications' : role.key === 'citizen' ? 'Updates on your complaints' : 'New alerts')}</p>
              {items.length === 0 ? <p className="px-3 py-4 text-sm text-slate-500">{t("You're all caught up.")}</p> : items.map((n) => (
                <button key={n.key} onClick={() => openNote(n)} className={`flex w-full items-start gap-3 rounded-lg px-3 py-2.5 text-left hover:bg-slate-50 ${n.unread ? 'bg-teal-50/60' : ''}`}>
                  <span className={`mt-0.5 grid h-7 w-7 shrink-0 place-items-center rounded-lg ${n.safety ? 'bg-red-50 text-red-600' : 'bg-amber-50 text-amber-600'}`}>
                    {n.safety ? <ShieldAlert className="h-4 w-4" /> : <Clock className="h-4 w-4" />}
                  </span>
                  <span className="min-w-0">
                    <span className="block truncate text-sm font-medium text-navy-900">{n.title}</span>
                    <span className="block truncate text-xs text-slate-500">{n.text}</span>
                    <span className="block text-[11px] text-slate-400">{timeAgo(n.at)}</span>
                  </span>
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="relative" ref={menuRef}>
          <button onClick={() => setMenuOpen((o) => !o)} className="flex items-center gap-2.5 rounded-xl px-2 py-1.5 hover:bg-slate-100">
            <span className="grid h-9 w-9 place-items-center rounded-full bg-teal-500 text-sm font-bold text-white">{user.initials}</span>
            <span className="hidden text-left sm:block">
              <span className="block text-sm font-semibold text-navy-900 leading-tight">{user.name}</span>
              <span className="block text-xs text-slate-500">{t(user.title)}</span>
            </span>
            <ChevronDown className="h-4 w-4 text-slate-400" />
          </button>

          {menuOpen && (
            <div className="absolute right-0 mt-2 w-64 card p-2 shadow-lg">
              {!isProduction && <p className="flex items-center gap-2 px-3 pb-1 pt-2 text-[11px] font-semibold text-slate-400">
                <Repeat2 className="h-3.5 w-3.5" /> {t(isLive ? 'Sign in as another role' : 'Switch role')}
              </p>}
              {!isProduction && roleList.map((r) => (
                <button key={r.key} onClick={() => switchRole(r.key)}
                  className={`flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-sm hover:bg-slate-50 ${r.key === role.key ? 'font-semibold text-teal-700' : 'text-slate-700'}`}>
                  <r.icon className="h-4 w-4" /> {t(r.label)}
                </button>
              ))}
              {!isProduction && <div className="my-1 border-t border-slate-100" />}
              {!isLive && <button onClick={reset} className="flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-sm text-slate-700 hover:bg-slate-50" title={t('Undo the changes made in this browser')}>
                <RotateCcw className="h-4 w-4" /> {t('Discard my changes')}
              </button>}
              {isLive && <button onClick={() => { setMenuOpen(false); navigate('/app/account') }} className="flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-sm text-slate-700 hover:bg-slate-50">
                <UserCog className="h-4 w-4" /> {t('Account & security')}
              </button>}
              <button onClick={() => { logout(); navigate('/login') }} className="flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-sm text-rose-600 hover:bg-rose-50">
                <LogOut className="h-4 w-4" /> {t('Sign out')}
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  )
}

async function loadServerNotifications() {
  const { unread, items } = await getNotifications(15)
  return {
    unread,
    items: items.map((n) => ({
      key: n.id, title: n.title, text: n.body, at: n.at, link: n.link, complaintId: n.complaint, unread: !n.read,
      safety: n.kind === 'escalation' || n.kind === 'reopen',
    })),
  }
}

async function loadNotifications(roleKey, name) {
  const items = await loadDemoNotifications(roleKey, name)
  return { unread: items.length, items }
}

async function loadDemoNotifications(roleKey, name) {
  if (roleKey === 'citizen') {
    const mine = await getCitizenComplaints(name)
    return mine
      .map((c) => ({ c, last: c.history.at(-1) }))
      .filter(({ last }) => last && last.status !== 'Submitted')
      .sort((a, b) => new Date(b.last.at) - new Date(a.last.at))
      .slice(0, 4)
      .map(({ c, last }) => ({ key: c.id, id: c.id, title: `${c.id}: ${last.status === 'Closed' ? 'Resolved & verified' : last.status}`, text: last.note, at: last.at }))
  }
  if (roleKey === 'admin') return []
  const alerts = await getAlerts()
  return alerts
    .filter((a) => a.status === 'New' && a.type !== 'Cluster')
    .sort((a, b) => (b.type === 'Safety') - (a.type === 'Safety') || new Date(b.createdAt) - new Date(a.createdAt))
    .slice(0, 6)
    .map((a) => ({ key: a.id, complaintId: a.complaintId, safety: a.type === 'Safety', title: `${a.type === 'Safety' ? 'Safety hazard' : 'Overdue'} · ${a.wardName}`, text: a.reason, at: a.createdAt }))
}
