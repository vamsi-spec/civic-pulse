import { useEffect, useState } from 'react'
import { CloudOff, RefreshCw, Trash2, UploadCloud } from 'lucide-react'
import { discardQueued, flushQueue, isLive, listQueue, onQueueChange, retryQueued } from '../../services'
import { fmtDateTime } from '../../utils/format'
import { t as tr, useLang } from '../../i18n'

const label = (i) => (i.kind === 'status' ? `${i.complaintId}: ${tr(i.body.status)}` : `${i.complaintId}: ${tr('repair photos')}`)

// Shown when the device is offline or work saved on this phone is waiting to be sent.
export default function OfflineBanner() {
  const { t } = useLang()
  const [online, setOnline] = useState(() => navigator.onLine)
  const [items, setItems] = useState([])
  const [open, setOpen] = useState(false)
  useEffect(() => {
    const up = () => setOnline(true)
    const down = () => setOnline(false)
    window.addEventListener('online', up)
    window.addEventListener('offline', down)
    listQueue().then(setItems)
    const stop = onQueueChange(setItems)
    return () => { window.removeEventListener('online', up); window.removeEventListener('offline', down); stop() }
  }, [])
  if (!isLive || (online && items.length === 0)) return null
  const refused = items.filter((i) => i.error)

  return (
    <div role="status" aria-live="polite" className={`no-print px-4 py-2.5 text-sm md:px-6 ${!online ? 'bg-amber-100 text-amber-900' : refused.length ? 'bg-rose-50 text-rose-900' : 'bg-sky-50 text-sky-900'}`}>
      <div className="flex flex-wrap items-center gap-2">
        {online ? <UploadCloud className="h-4 w-4 shrink-0" /> : <CloudOff className="h-4 w-4 shrink-0" />}
        <span className="flex-1">
          {!online ? t('You are offline. Work you save stays on this phone and is sent when the network is back.') : refused.length ? t('{n} saved update(s) refused by the server.', { n: refused.length }) : t('Sending work saved on this phone…')}
          {items.length > 0 && <> {' '}<button className="font-semibold underline" onClick={() => setOpen((o) => !o)}>{t('{n} waiting', { n: items.length })}</button></>}
        </span>
        {online && items.length > 0 && <button className="btn-ghost px-2 py-1 text-xs" onClick={() => flushQueue()}><RefreshCw className="h-3.5 w-3.5" />{t('Send now')}</button>}
      </div>
      {open && items.length > 0 && (
        <ul className="mt-2 space-y-1">
          {items.map((i) => (
            <li key={i.id} className="flex flex-wrap items-center gap-2 rounded-lg bg-white/70 px-3 py-1.5 text-xs">
              <span className="flex-1"><span className="font-semibold">{label(i)}</span> · {t('saved')} {fmtDateTime(i.savedAt)}{i.error && <span className="block text-rose-700">{i.error}</span>}</span>
              {i.error && <button className="btn-ghost px-2 py-0.5 text-xs" onClick={() => retryQueued(i.id)}>{t('Retry')}</button>}
              {i.error && <button className="btn-ghost px-2 py-0.5 text-xs text-rose-700" onClick={() => { if (window.confirm(t('Delete this saved update from the phone?'))) discardQueued(i.id) }}><Trash2 className="h-3.5 w-3.5" />{t('Discard')}</button>}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
