import { useEffect, useState } from 'react'
import Modal from '../ui/Modal'
import { appNow, getSession } from '../../services/api'
import { useLang } from '../../i18n'

// Auth plan A2: staff sessions end after a period without activity (15 min for administrators, 30 min for most staff,
// 2 h for field staff). Every API answer says when (X-Session-Expires); two minutes before, this asks whether the
// person is still there. "Stay signed in" counts as activity; doing nothing signs this browser out.
const WARN_S = 120

export default function SessionTimeout({ onExpired }) {
  const { t } = useLang()
  const [expiresAt, setExpiresAt] = useState(null)
  const [now, setNow] = useState(() => appNow().getTime())
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    const onExpiry = (e) => setExpiresAt(new Date(e.detail).getTime())
    window.addEventListener('civicpulse:session-expires', onExpiry)
    const tick = setInterval(() => setNow(appNow().getTime()), 5000)
    return () => { window.removeEventListener('civicpulse:session-expires', onExpiry); clearInterval(tick) }
  }, [])

  const left = expiresAt ? Math.round((expiresAt - now) / 1000) : Infinity
  useEffect(() => { if (left <= 0) onExpired() }, [left <= 0]) // eslint-disable-line react-hooks/exhaustive-deps

  const stay = async () => {
    setBusy(true)
    try {
      const r = await getSession()
      if (!r?.user) onExpired()
    } catch { /* offline: the server decides when the request arrives */ } finally { setBusy(false) }
  }

  const open = left > 0 && left <= WARN_S
  return (
    <Modal open={open} title={t('Still there?')} onClose={stay}
      footer={(
        <div className="flex justify-end gap-2">
          <button type="button" className="btn-ghost" onClick={onExpired}>{t('Sign out')}</button>
          <button type="button" className="btn-primary" data-autofocus disabled={busy} onClick={stay}>{t('Stay signed in')}</button>
        </div>
      )}>
      <p className="text-sm" role="timer" aria-live="polite">
        {t('For your security you will be signed out in {n} seconds because nothing has happened for a while.', { n: Math.max(left, 0) })}
      </p>
    </Modal>
  )
}
