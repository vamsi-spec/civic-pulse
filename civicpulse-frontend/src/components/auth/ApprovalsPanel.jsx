import { useEffect, useState } from 'react'
import { ShieldAlert } from 'lucide-react'
import { decideApproval, getApprovals } from '../../services'
import { useToast } from '../../context/ToastContext'
import { timeAgo } from '../../utils/format'

// Auth plan A4 (four-eyes rule): resetting an administrator's or the commissioner's second step, and making someone
// an administrator, wait here until a *different* administrator approves them (24 hours).
export default function ApprovalsPanel({ version, onDecided }) {
  const toast = useToast()
  const [items, setItems] = useState([])
  const [busy, setBusy] = useState(false)
  const load = () => getApprovals().then(setItems).catch(() => setItems([]))
  useEffect(() => {
    load()
    const onAsked = () => load()
    window.addEventListener('civicpulse:pending-approval', onAsked)
    return () => window.removeEventListener('civicpulse:pending-approval', onAsked)
  }, [version])

  if (!items.length) return null
  const decide = async (a, approve) => {
    setBusy(true)
    try {
      await decideApproval(a.id, approve)
      toast(approve ? `Approved: ${a.label.toLowerCase()} (${a.target.name})` : 'Request refused')
      await load(); onDecided?.()
    } catch (err) { toast(err.message, 'error') } finally { setBusy(false) }
  }
  return (
    <section aria-labelledby="approvals-title" className="rounded-xl border border-amber-300 bg-amber-50 px-5 py-4 text-sm text-amber-900">
      <h2 id="approvals-title" className="flex items-center gap-2 font-semibold"><ShieldAlert className="h-4 w-4" />Waiting for approval by a second administrator</h2>
      <ul className="mt-2 space-y-2">
        {items.map((a) => (
          <li key={a.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-white px-3 py-2 ring-1 ring-amber-200">
            <span><strong>{a.label}</strong>: {a.target.name} ({a.target.staffCode}) · asked by {a.requestedBy} {timeAgo(a.requestedAt)}</span>
            {a.canDecide ? (
              <span className="flex gap-2">
                <button type="button" className="btn-primary px-3 py-1 text-xs" disabled={busy} onClick={() => decide(a, true)}>Approve</button>
                <button type="button" className="btn-outline px-3 py-1 text-xs" disabled={busy} onClick={() => decide(a, false)}>Refuse</button>
              </span>
            ) : <span className="text-xs text-amber-800">Another administrator must decide</span>}
          </li>
        ))}
      </ul>
    </section>
  )
}
