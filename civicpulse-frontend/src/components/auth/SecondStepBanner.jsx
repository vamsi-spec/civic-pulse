import { useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { ShieldCheck, X } from 'lucide-react'
import { useLang } from '../../i18n'

// Auth plan A4: staff have a few days (MFA_GRACE_DAYS) to add a passkey or the authenticator app. Until then this
// reminds them; afterwards only the account page works until they do.
export default function SecondStepBanner({ dueBy }) {
  const { t } = useLang()
  const { pathname } = useLocation()
  const [hidden, setHidden] = useState(false)
  if (!dueBy || hidden || pathname.startsWith('/app/account')) return null
  const date = new Date(dueBy).toLocaleDateString('en-IN', { day: 'numeric', month: 'long' })
  return (
    <div role="status" className="fixed inset-x-3 bottom-3 z-[800] mx-auto flex max-w-2xl items-center gap-3 rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900 shadow-lg">
      <ShieldCheck className="h-5 w-5 shrink-0" />
      <p className="flex-1">{t('Add a second sign-in step (a passkey or authenticator app) by {date}. After that date, only the account page works until you do.', { date })}</p>
      <Link to="/app/account" className="btn-primary whitespace-nowrap px-3 py-1.5 text-xs">{t('Set up now')}</Link>
      <button type="button" className="rounded p-1 hover:bg-amber-100" onClick={() => setHidden(true)} aria-label={t('Hide for now')}><X className="h-4 w-4" /></button>
    </div>
  )
}
