import { useEffect, useState } from 'react'
import { LifeBuoy } from 'lucide-react'
import Card from '../ui/Card'
import Badge from '../ui/Badge'
import { newRecoveryCodes, recoveryCodesLeft } from '../../services'

// Auth plan A4: ten single-use codes for the day the phone is lost. Shown once; print them or keep them in a
// password manager, not on the same phone.
export default function RecoveryCodesCard({ hasSecondStep, usedNotice }) {
  const [left, setLeft] = useState(null)
  const [codes, setCodes] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => { recoveryCodesLeft().then((r) => setLeft(r.left)).catch(() => setLeft(null)) }, [hasSecondStep])

  const make = async () => {
    if (left > 0 && !window.confirm('Make new codes? The codes you have now will stop working.')) return
    setBusy(true); setError('')
    try { const r = await newRecoveryCodes(); setCodes(r.codes); setLeft(r.left) } catch (err) { setError(err.message) } finally { setBusy(false) }
  }
  const download = () => {
    const text = `CivicPulse recovery codes (each works once)\nMade ${new Date().toLocaleString()}\n\n${codes.join('\n')}\n`
    const url = URL.createObjectURL(new Blob([text], { type: 'text/plain' }))
    const a = Object.assign(document.createElement('a'), { href: url, download: 'civicpulse-recovery-codes.txt' })
    document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 5000)
  }

  return (
    <Card title={<span className="flex items-center gap-2"><LifeBuoy className="h-4 w-4" />Recovery codes</span>}
      subtitle="For a lost or broken phone: each code signs you in once"
      action={left === null ? null : <Badge tone={left > 3 ? 'resolved' : left > 0 ? 'medium' : 'neutral'}>{left} left</Badge>}>
      {usedNotice !== undefined && (
        <p role="status" className="mb-3 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
          You signed in with a recovery code ({usedNotice} left). Every other device was signed out. Set up your passkey or authenticator app again and make new codes.
        </p>
      )}
      {!hasSecondStep ? <p className="text-sm text-slate-500">Set up a passkey or the authenticator app first.</p> : codes ? (
        <div className="space-y-3">
          <p className="text-sm font-medium text-rose-700">Save these now. They will not be shown again.</p>
          <ol className="grid grid-cols-2 gap-1 rounded-lg bg-slate-50 p-3 font-mono text-sm text-navy-900">
            {codes.map((c) => <li key={c}>{c}</li>)}
          </ol>
          <div className="flex gap-2">
            <button type="button" className="btn-outline py-2" onClick={download}>Download</button>
            <button type="button" className="btn-outline py-2" onClick={() => window.print()}>Print</button>
            <button type="button" className="btn-ghost py-2" onClick={() => setCodes(null)}>I have saved them</button>
          </div>
        </div>
      ) : (
        <button type="button" className="btn-outline py-2" disabled={busy} onClick={make}>{left ? 'Make new codes' : 'Make recovery codes'}</button>
      )}
      {error && <p role="alert" className="mt-2 text-sm text-rose-600">{error}</p>}
    </Card>
  )
}
