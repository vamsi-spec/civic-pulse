import { NavLink } from 'react-router-dom'
import { X } from 'lucide-react'
import Logo from '../ui/Logo'
import { useAuth } from '../../context/AuthContext'
import { useLang } from '../../i18n'

export default function Sidebar({ open, onClose }) {
  const { role } = useAuth()
  const { t } = useLang()
  return (
    <>
      {open && <div className="fixed inset-0 z-30 bg-navy-950/30 lg:hidden" onClick={onClose} aria-hidden="true" />}
      <aside className={`fixed inset-y-0 left-0 z-40 flex w-64 flex-col border-r border-line bg-white transition-transform lg:translate-x-0 ${open ? 'translate-x-0' : '-translate-x-full'}`}>
        <div className="flex h-16 items-center justify-between border-b border-line px-5">
          <Logo />
          <button className="text-muted hover:text-navy-900 lg:hidden" onClick={onClose} aria-label={t('Close menu')}><X className="h-5 w-5" /></button>
        </div>

        <p className="px-5 pt-4 text-xs text-muted">{t('Signed in as')} <span className="font-semibold text-navy-900">{t(role.label)}</span></p>

        <nav aria-label={t('Main menu')} className="flex-1 overflow-y-auto px-3 pb-6 scrollbar-thin">
          {role.menu.map((group) => (
            <div key={group.section} className="mt-5">
              <p className="px-3 pb-1 text-xs font-semibold text-muted">{t(group.section)}</p>
              {group.items.map(({ path, label, icon: Icon }) => (
                <NavLink
                  key={path}
                  to={`/app/${path}`}
                  onClick={onClose}
                  className={({ isActive }) =>
                    `relative flex items-center gap-3 rounded-md px-3 py-2 text-sm transition-colors ${
                      isActive ? 'bg-teal-50 font-semibold text-teal-800' : 'text-navy-700 hover:bg-canvas'
                    }`
                  }
                >
                  {({ isActive }) => (
                    <>
                      {isActive && <span className="absolute inset-y-1.5 left-0 w-[3px] rounded-r bg-teal-600" />}
                      <Icon className={`h-[18px] w-[18px] ${isActive ? 'text-teal-700' : 'text-slate-400'}`} />
                      {t(label)}
                    </>
                  )}
                </NavLink>
              ))}
            </div>
          ))}
        </nav>

        <div className="border-t border-line px-5 py-3 text-[11px] text-muted">CivicPulse · Visakhapatnam</div>
      </aside>
    </>
  )
}
