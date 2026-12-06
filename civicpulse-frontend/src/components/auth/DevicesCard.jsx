import { useEffect, useState } from 'react'
import { LogOut, MonitorSmartphone } from 'lucide-react'
import Card from '../ui/Card'
import { apiFetch, apiGet, apiPost } from '../../services/api'
import { useToast } from '../../context/ToastContext'
import { useLang } from '../../i18n'
import { timeAgo } from '../../utils/format'

// Auth plan A5: every browser this account is signed in on, with a button to sign each one out.
export default function DevicesCard({ onSignedOut }) {
  const toast = useToast()
  const { t } = useLang()
  const [list, setList] = useState(null)
  const [busy, setBusy] = useState(false)
  const load = () => apiGet('/api/auth/sessions/').then(setList).catch(() => setList([]))
  useEffect(() => { load() }, [])

  const end = async (s) => {
    setBusy(true)
    try { await apiFetch(`/api/auth/sessions/${s.id}/`, { method: 'DELETE' }); toast(t('{device} was signed out', { device: s.device })); await load() } catch (err) { toast(err.message, 'error') } finally { setBusy(false) }
  }
  const all = async () => {
    setBusy(true)
    try {
      await apiPost('/api/auth/logout-all/')
      toast(t('Signed out on every device'))
      onSignedOut()
    } catch (err) { toast(err.message, 'error'); setBusy(false) }
  }
  return (
    <Card title={<span className="flex items-center gap-2"><MonitorSmartphone className="h-4 w-4" />{t('Devices')}</span>} subtitle={t('Where your account is signed in now')}>
      {!list ? <p className="text-sm text-slate-500">{t('Loading…')}</p> : (
        <ul className="mb-3 divide-y divide-slate-100 rounded-lg border border-slate-200 text-sm">
          {list.map((s) => (
            <li key={s.id} className="flex items-center justify-between gap-2 px-3 py-2">
              <div>
                <p className="font-medium text-navy-900">{s.device}{s.current && <span className="ml-2 rounded bg-teal-50 px-1.5 py-0.5 text-xs text-teal-700">{t('This device')}</span>}</p>
                <p className="text-xs text-slate-500">{t('Active {when}', { when: timeAgo(s.lastSeenAt) })}{s.ip ? ` · ${s.ip}` : ''}</p>
              </div>
              {!s.current && <button type="button" className="btn-ghost px-2 py-1 text-xs" disabled={busy} onClick={() => end(s)}><LogOut className="h-3.5 w-3.5" />{t('Sign out')}</button>}
            </li>
          ))}
        </ul>
      )}
      <button className="btn-outline py-2" disabled={busy} onClick={all}>{t('Sign out of all devices')}</button>
      <p className="mt-2 text-xs text-slate-500">{t('Every device, including this one, must sign in again.')}</p>
    </Card>
  )
}
