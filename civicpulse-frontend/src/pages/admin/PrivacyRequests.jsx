import { useState } from 'react'
import { FileLock2 } from 'lucide-react'
import PageHeader from '../../components/ui/PageHeader'
import Badge from '../../components/ui/Badge'
import Modal from '../../components/ui/Modal'
import Skeleton from '../../components/ui/Skeleton'
import EmptyState from '../../components/ui/EmptyState'
import { useData } from '../../hooks'
import { useToast } from '../../context/ToastContext'
import { getPrivacyRequests, isLive, resolvePrivacyRequest } from '../../services'
import { fmtDate } from '../../utils/format'

// Requests from people about their personal data (DPDP Act 2023). Each must be answered within 90 days.
export default function PrivacyRequests() {
  const toast = useToast()
  const [version, setVersion] = useState(0)
  const list = useData(getPrivacyRequests, [version])
  const [open, setOpen] = useState(null)
  const [answer, setAnswer] = useState({ status: 'done', response: '' })

  if (!isLive) return <div className="card"><EmptyState icon={FileLock2} title="Privacy requests need the CivicPulse server" /></div>
  const rows = list.data ?? []
  const waiting = rows.filter((r) => r.status === 'open')
  const save = async () => {
    try {
      await resolvePrivacyRequest(open.id, answer.status, answer.response)
      toast('Answer sent to the person')
      setOpen(null)
      setVersion((v) => v + 1)
    } catch { /* banner */ }
  }

  return (
    <div className="space-y-6">
      <PageHeader title="Privacy Requests" icon={FileLock2}
        subtitle={`${waiting.length} open, ${waiting.filter((r) => r.overdue).length} past the 90-day limit. Erasure and downloads are self-service; these need a person.`} />
      {!list.data ? <Skeleton className="h-64" /> : rows.length === 0 ? (
        <div className="card"><EmptyState icon={FileLock2} title="No privacy requests" text="Requests from citizens about their data appear here." /></div>
      ) : (
        <div className="card overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr className="text-left text-xs text-slate-500"><th className="px-4 py-3">Received</th><th>Person</th><th>Request</th><th>Answer by</th><th>Status</th><th className="pr-4" /></tr></thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id} className="border-t border-slate-100 align-top">
                  <td className="whitespace-nowrap px-4 py-3">{fmtDate(r.createdAt)}</td>
                  <td className="py-3">{r.person}</td>
                  <td className="max-w-md py-3"><span className="font-medium text-navy-900">{r.kindLabel}</span><span className="block text-xs text-slate-600">{r.details}</span>
                    {r.response && <span className="mt-1 block text-xs text-slate-500">Answer: {r.response}</span>}</td>
                  <td className={`whitespace-nowrap py-3 ${r.overdue ? 'font-semibold text-rose-700' : ''}`}>{fmtDate(r.dueAt)}</td>
                  <td className="py-3"><Badge tone={r.status === 'open' ? (r.overdue ? 'overdue' : 'open') : r.status === 'done' ? 'resolved' : 'neutral'}>{r.status}</Badge></td>
                  <td className="py-3 pr-4">{r.status === 'open' && <button className="btn-outline px-3 py-1.5 text-xs" onClick={() => { setOpen(r); setAnswer({ status: 'done', response: '' }) }}>Answer</button>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <Modal open={!!open} title="Answer the request" onClose={() => setOpen(null)}
        footer={<><button className="btn-ghost" onClick={() => setOpen(null)}>Cancel</button><button className="btn-primary" disabled={answer.response.trim().length < 10} onClick={save}>Send answer</button></>}>
        {open && <p className="text-sm text-slate-600"><strong>{open.kindLabel}</strong> from {open.person}: {open.details || '(no details)'}</p>}
        <div className="mt-4 flex gap-4 text-sm">
          {[['done', 'Done'], ['refused', 'Refused, with reasons']].map(([v, l]) => (
            <label key={v} className="flex items-center gap-2"><input type="radio" name="status" className="accent-teal-600" checked={answer.status === v} onChange={() => setAnswer((a) => ({ ...a, status: v }))} />{l}</label>
          ))}
        </div>
        <textarea className="input mt-3 h-28" aria-label="Answer to the person" placeholder="What was done, or why it cannot be done (the person sees this)" value={answer.response} onChange={(e) => setAnswer((a) => ({ ...a, response: e.target.value }))} />
      </Modal>
    </div>
  )
}
