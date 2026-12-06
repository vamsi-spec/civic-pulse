import { useState } from 'react'
import { Lock, MessageSquare, Send } from 'lucide-react'
import Card from '../ui/Card'
import Skeleton from '../ui/Skeleton'
import { useData } from '../../hooks'
import { addNote, getNotes, isLive } from '../../services'
import { fmtDateTime } from '../../utils/format'
import { useLang } from '../../i18n'

// Staff: internal notes plus messages the citizen can see. Citizen: the messages only, and can reply.
export default function NotesPanel({ complaintId, citizen = false }) {
  const { t } = useLang()
  const [version, setVersion] = useState(0)
  const notes = useData(() => getNotes(complaintId), [complaintId, version])
  const [text, setText] = useState('')
  const [internal, setInternal] = useState(!citizen)
  const [busy, setBusy] = useState(false)
  if (!isLive) return null

  const send = async (e) => {
    e.preventDefault()
    if (text.trim().length < 2) return
    setBusy(true)
    try {
      await addNote(complaintId, text.trim(), citizen ? false : internal)
      setText('')
      setVersion((v) => v + 1)
    } catch { /* the error banner explains */ } finally { setBusy(false) }
  }

  const title = t(citizen ? 'Messages with GVMC' : 'Notes & messages')
  const subtitle = t(citizen ? 'Ask a question or answer one from the ward office' : 'Internal notes are for staff only; messages go to the citizen')
  return (
    <Card title={title} subtitle={subtitle}>
      {!notes.data ? <Skeleton className="h-16" /> : notes.data.length === 0 ? (
        <p className="text-sm text-slate-500">{t(citizen ? 'No messages yet.' : 'No notes yet.')}</p>
      ) : (
        <ul className="max-h-80 space-y-2 overflow-y-auto pr-1">
          {notes.data.map((n) => (
            <li key={n.id} className={`rounded-xl px-3 py-2 text-sm ${n.internal ? 'bg-amber-50 ring-1 ring-amber-100' : n.role === 'citizen' ? 'bg-sky-50 ring-1 ring-sky-100' : 'bg-slate-50 ring-1 ring-slate-100'}`}>
              <p className="flex flex-wrap items-center gap-1.5 text-[11px] text-slate-500">
                {n.internal ? <Lock className="h-3 w-3 text-amber-600" /> : <MessageSquare className="h-3 w-3" />}
                <span className="font-semibold text-navy-900">{n.mine ? t('You') : t(n.author)}</span>
                {!citizen && <span>{t(n.internal ? 'internal note' : n.role === 'citizen' ? 'citizen' : 'to citizen')}</span>}
                <span>· {fmtDateTime(n.at)}</span>
              </p>
              <p className="mt-0.5 whitespace-pre-wrap text-slate-700">{n.text}</p>
            </li>
          ))}
        </ul>
      )}
      <form onSubmit={send} className="mt-3 space-y-2">
        <textarea className="input h-20" maxLength={1000} aria-label={title} placeholder={t(citizen ? 'Write to the ward office…' : internal ? 'Internal note (staff only)…' : 'Message to the citizen…')}
          value={text} onChange={(e) => setText(e.target.value)} />
        <div className="flex items-center justify-between gap-2">
          {!citizen ? (
            <label className="flex items-center gap-2 text-xs text-slate-600">
              <input type="checkbox" className="accent-teal-600" checked={!internal} onChange={(e) => setInternal(!e.target.checked)} />
              {t('Visible to the citizen')}
            </label>
          ) : <span />}
          <button className="btn-primary py-1.5" disabled={busy || text.trim().length < 2}><Send className="h-4 w-4" />{t('Send')}</button>
        </div>
      </form>
    </Card>
  )
}
