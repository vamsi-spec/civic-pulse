import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Download, FileLock2, Trash2 } from 'lucide-react'
import Card from '../ui/Card'
import Modal from '../ui/Modal'
import Badge from '../ui/Badge'
import { useData } from '../../hooks'
import { useAuth } from '../../context/AuthContext'
import { useToast } from '../../context/ToastContext'
import { deleteMyAccount, downloadMyData, getPrivacyInfo, getPrivacyRequests, makePrivacyRequest } from '../../services'
import { fmtDate } from '../../utils/format'
import { useLang } from '../../i18n'

const KINDS = [
  ['correction', 'Correct my data'],
  ['grievance', 'Complaint about how my data is handled'],
  ['nomination', 'Nominate someone to act for me'],
  ['access', 'A summary of my data'],
]

// "Your data and privacy" (DPDP Act 2023 s.11–14): download, delete, and requests to the grievance officer.
export default function YourDataCard() {
  const { t } = useLang()
  const toast = useToast()
  const navigate = useNavigate()
  const { user, logout } = useAuth()
  const info = useData(getPrivacyInfo)
  const [version, setVersion] = useState(0)
  const requests = useData(getPrivacyRequests, [version])
  const [busy, setBusy] = useState(false)
  const [confirm, setConfirm] = useState(false)
  const [typed, setTyped] = useState('')
  const [form, setForm] = useState({ kind: 'correction', details: '' })
  const citizen = user.role === 'citizen'

  const download = async () => {
    setBusy(true)
    try { await downloadMyData(); toast(t('Your data has been downloaded.')) } catch { /* banner */ } finally { setBusy(false) }
  }
  const erase = async () => {
    setBusy(true)
    try {
      await deleteMyAccount()
      logout()
      navigate('/', { replace: true })
    } catch { setBusy(false) }
  }
  const send = async (e) => {
    e.preventDefault()
    setBusy(true)
    try {
      const r = await makePrivacyRequest(form.kind, form.details)
      toast(t('Request sent. You will get an answer by {when}.', { when: fmtDate(r.dueAt) }))
      setForm({ kind: 'correction', details: '' })
      setVersion((v) => v + 1)
    } catch { /* banner */ } finally { setBusy(false) }
  }

  return (
    <Card title={<span className="flex items-center gap-2"><FileLock2 className="h-4 w-4" />{t('Your data and privacy')}</span>}
      subtitle={<Link to="/privacy" className="text-teal-700 hover:underline">{t('Read the privacy notice')}</Link>}>
      <div className="flex flex-wrap gap-2">
        <button className="btn-outline py-2" disabled={busy} onClick={download}><Download className="h-4 w-4" />{t('Download my data')}</button>
        {citizen && <button className="btn-ghost py-2 text-rose-700" disabled={busy} onClick={() => { setTyped(''); setConfirm(true) }}><Trash2 className="h-4 w-4" />{t('Delete my account')}</button>}
      </div>

      <form className="mt-5 space-y-2 border-t border-slate-100 pt-4" onSubmit={send}>
        <p className="text-sm font-semibold text-navy-900">{t('Ask the grievance officer')}</p>
        <select className="input" aria-label={t('What is the request about?')} value={form.kind} onChange={(e) => setForm((f) => ({ ...f, kind: e.target.value }))}>
          {KINDS.map(([k, l]) => <option key={k} value={k}>{t(l)}</option>)}
        </select>
        <textarea className="input h-20" maxLength={2000} aria-label={t('Details')} placeholder={t('What should be done? For a correction, say what is wrong and what is right.')}
          value={form.details} onChange={(e) => setForm((f) => ({ ...f, details: e.target.value }))} />
        <button className="btn-primary py-2" disabled={busy || (form.kind !== 'access' && form.details.trim().length < 10)}>{t('Send request')}</button>
        {info.data && <p className="text-xs text-slate-500">{t('Answered within {n} days. Grievance Officer: {name}, {email}', { n: info.data.responseDays, name: info.data.grievanceOfficer.name, email: info.data.grievanceOfficer.email })}</p>}
      </form>

      {requests.data?.length > 0 && (
        <ul className="mt-4 space-y-2">
          {requests.data.map((r) => (
            <li key={r.id} className="rounded-lg bg-slate-50 px-3 py-2 text-sm">
              <span className="flex flex-wrap items-center gap-2">
                <span className="font-medium text-navy-900">{t(r.kindLabel)}</span>
                <Badge tone={r.status === 'open' ? 'open' : r.status === 'done' ? 'resolved' : 'neutral'}>{t(r.status === 'open' ? 'Open' : r.status === 'done' ? 'Done' : 'Refused')}</Badge>
                <span className="text-xs text-slate-500">{fmtDate(r.createdAt)}{r.status === 'open' && ` · ${t('answer by {when}', { when: fmtDate(r.dueAt) })}`}</span>
              </span>
              {r.response && <span className="mt-1 block text-slate-700">{r.response}</span>}
            </li>
          ))}
        </ul>
      )}

      <Modal open={confirm} title={t('Delete my account')} onClose={() => setConfirm(false)}
        footer={<><button className="btn-ghost" onClick={() => setConfirm(false)}>{t('Cancel')}</button>
          <button className="btn bg-rose-700 text-white hover:bg-rose-800" disabled={busy || typed !== 'DELETE'} onClick={erase}>{t('Delete my account')}</button></>}>
        <p className="text-sm text-slate-700">{t('Your account, name and mobile number will be removed and you will be signed out on every device. Complaints you made stay as municipal records, without your name or number, so the work on them can continue. This cannot be undone.')}</p>
        <label className="mt-4 block text-sm"><span className="text-slate-600">{t('Type DELETE to confirm')}</span>
          <input className="input mt-1 font-mono" value={typed} onChange={(e) => setTyped(e.target.value)} autoComplete="off" /></label>
      </Modal>
    </Card>
  )
}
