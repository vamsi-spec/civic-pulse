import { useState } from 'react'
import { RotateCcw, Star } from 'lucide-react'
import Card from '../ui/Card'
import { isLive, rateComplaint, reopenComplaint, appNow } from '../../services'
import { fmtDateTime } from '../../utils/format'
import { useLang } from '../../i18n'

// Shown to the citizen who reported it, once the complaint is resolved or closed.
export default function CitizenFeedback({ complaint: c, onChange }) {
  const { t } = useLang()
  const [rating, setRating] = useState(c.rating ?? 0)
  const [feedback, setFeedback] = useState(c.feedback ?? '')
  const [reason, setReason] = useState('')
  const [showReopen, setShowReopen] = useState(false)
  const [busy, setBusy] = useState(false)
  if (!isLive || !['Resolved', 'Closed'].includes(c.status)) return null
  const canReopen = c.reopenUntil && new Date(c.reopenUntil) > appNow()

  const run = async (fn) => {
    setBusy(true)
    try { await fn(); onChange?.() } catch { /* the error banner explains */ } finally { setBusy(false) }
  }

  return (
    <Card title={t('How did we do?')} subtitle={c.rating ? t('You rated this {n}/5. You can change it.', { n: c.rating }) : t('Rate the repair. It helps GVMC improve.')}>
      <div className="flex items-center gap-1" role="radiogroup" aria-label={t('Rating')}>
        {[1, 2, 3, 4, 5].map((n) => (
          <button key={n} type="button" aria-label={t('{n} of 5', { n })} aria-pressed={n === rating} onClick={() => setRating(n)} className="p-0.5">
            <Star className={`h-7 w-7 ${n <= rating ? 'fill-amber-400 text-amber-400' : 'text-slate-300'}`} />
          </button>
        ))}
      </div>
      <textarea className="input mt-3 h-16" maxLength={500} aria-label={t('Anything to add? (optional)')} placeholder={t('Anything to add? (optional)')} value={feedback} onChange={(e) => setFeedback(e.target.value)} />
      <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
        <button className="btn-primary py-2" disabled={busy || !rating} onClick={() => run(() => rateComplaint(c.id, rating, feedback))}>{t('Submit rating')}</button>
        {canReopen && !showReopen && (
          <button className="btn-ghost py-2 text-rose-600" onClick={() => setShowReopen(true)}><RotateCcw className="h-4 w-4" />{t('It is not fixed')}</button>
        )}
      </div>
      {canReopen && showReopen && (
        <div className="mt-4 rounded-xl bg-rose-50 p-3">
          <p className="text-sm font-semibold text-rose-800">{t('Reopen this complaint')}</p>
          <p className="text-xs text-rose-700">{t('You can do this until {when}. The ward office will be told straight away.', { when: fmtDateTime(c.reopenUntil) })}</p>
          <textarea className="input mt-2 h-16" maxLength={500} aria-label={t('What is still wrong?')} placeholder={t('What is still wrong?')} value={reason} onChange={(e) => setReason(e.target.value)} />
          <div className="mt-2 flex justify-end gap-2">
            <button className="btn-ghost py-1.5" onClick={() => setShowReopen(false)}>{t('Cancel')}</button>
            <button className="btn py-1.5 bg-rose-600 text-white hover:bg-rose-700" disabled={busy || reason.trim().length < 5}
              onClick={() => run(() => reopenComplaint(c.id, reason.trim()))}>{t('Reopen')}</button>
          </div>
        </div>
      )}
      {!canReopen && c.reopenUntil && <p className="mt-3 text-xs text-slate-500">{t('The 7-day window to reopen has passed. If the problem is back, please report it again.')}</p>}
    </Card>
  )
}
