import { useEffect, useState } from 'react'
import { Bell } from 'lucide-react'
import Card from '../ui/Card'
import { getNotificationPrefs, saveNotificationPrefs } from '../../services'
import { useLang } from '../../i18n'

// Citizens choose text messages; staff choose instant emails and the 08:00 daily summary.
export default function NotificationPrefs({ citizen }) {
  const { t } = useLang()
  const [prefs, setPrefs] = useState(null)
  useEffect(() => { getNotificationPrefs().then(setPrefs).catch(() => {}) }, [])
  const toggle = async (key) => {
    const next = { ...prefs, [key]: !prefs[key] }
    setPrefs(next)
    try { setPrefs(await saveNotificationPrefs({ [key]: next[key] })) } catch { setPrefs(prefs) }
  }
  const rows = citizen
    ? [['sms', 'Text messages (SMS)', 'When your complaint is registered, assigned, needs information, fixed, closed or reopened.']]
    : [['email', 'Email for urgent items', 'New jobs, escalations, reopened and transferred complaints.'],
       ['dailyDigest', 'Daily summary email', 'At 08:00, a list of your unread notifications from the last 24 hours.']]
  return (
    <Card title={<span className="flex items-center gap-2"><Bell className="h-4 w-4" />{t('Notifications')}</span>}
      subtitle={t('The bell in the top bar always shows every update.')}>
      {!prefs ? <p className="text-sm text-slate-500">{t('Loading…')}</p> : (
        <div className="space-y-3">
          {rows.map(([key, label, hint]) => (
            <label key={key} className="flex cursor-pointer items-start justify-between gap-4 rounded-xl border border-slate-200 p-3">
              <span><span className="block text-sm font-medium text-navy-900">{t(label)}</span><span className="block text-xs text-slate-500">{t(hint)}</span></span>
              <input type="checkbox" role="switch" className="mt-1 h-5 w-5 accent-teal-600" checked={!!prefs[key]} onChange={() => toggle(key)} />
            </label>
          ))}
        </div>
      )}
    </Card>
  )
}
