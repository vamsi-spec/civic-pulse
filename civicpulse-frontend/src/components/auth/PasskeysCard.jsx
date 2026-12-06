import { useEffect, useState } from 'react'
import { Fingerprint, Trash2 } from 'lucide-react'
import Card from '../ui/Card'
import Badge from '../ui/Badge'
import { useToast } from '../../context/ToastContext'
import { addPasskey, listPasskeys, passkeysSupported, removePasskey } from '../../services'
import { timeAgo } from '../../utils/format'

// Auth plan A4: passkeys are the easiest and safest second step: fingerprint, face or screen lock on the phone or
// computer, and they cannot be used on a fake copy of the site.
export default function PasskeysCard({ onChanged }) {
  const toast = useToast()
  const [data, setData] = useState(null)
  const [name, setName] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const load = () => listPasskeys().then(setData).catch((err) => setError(err.message))
  useEffect(() => { load() }, [])

  const add = async (e) => {
    e.preventDefault()
    setBusy(true); setError('')
    try {
      await addPasskey(name.trim() || defaultName())
      setName('')
      toast('Passkey added')
      await load(); await onChanged?.()
    } catch (err) { setError(err.message) } finally { setBusy(false) }
  }
  const remove = async (p) => {
    if (!window.confirm(`Remove the passkey "${p.name}"? It will no longer sign you in.`)) return
    setBusy(true); setError('')
    try { await removePasskey(p.id); toast('Passkey removed'); await load(); await onChanged?.() } catch (err) { setError(err.message) } finally { setBusy(false) }
  }

  const list = data?.passkeys ?? []
  return (
    <Card title={<span className="flex items-center gap-2"><Fingerprint className="h-4 w-4" />Passkeys</span>}
      subtitle="Sign in with your fingerprint, face or screen lock instead of typing a code"
      action={<Badge tone={list.length ? 'resolved' : 'neutral'}>{list.length ? `${list.length} set up` : 'None'}</Badge>}>
      {!passkeysSupported() && <p className="mb-3 text-sm text-amber-700">This browser cannot use passkeys. Use the authenticator app, or open CivicPulse in an up-to-date Chrome, Edge or Safari.</p>}
      {list.length > 0 && (
        <ul className="mb-3 divide-y divide-slate-100 rounded-lg border border-slate-200 text-sm">
          {list.map((p) => (
            <li key={p.id} className="flex items-center justify-between gap-2 px-3 py-2">
              <div>
                <p className="font-medium text-navy-900">{p.name}</p>
                <p className="text-xs text-slate-500">Added {timeAgo(p.createdAt)}{p.lastUsedAt ? ` · last used ${timeAgo(p.lastUsedAt)}` : ' · not used yet'}{p.synced ? ' · synced across devices' : ''}</p>
              </div>
              <button type="button" className="btn-ghost px-2 py-1 text-xs text-rose-700" disabled={busy} onClick={() => remove(p)} aria-label={`Remove passkey ${p.name}`}><Trash2 className="h-3.5 w-3.5" />Remove</button>
            </li>
          ))}
        </ul>
      )}
      {passkeysSupported() && (
        <form className="flex flex-wrap items-center gap-2" onSubmit={add}>
          <input className="input w-56" maxLength={60} placeholder={defaultName()} aria-label="Name for the new passkey" value={name} onChange={(e) => setName(e.target.value)} />
          <button className="btn-primary py-2" disabled={busy}>{busy ? 'Waiting for your device…' : 'Add a passkey'}</button>
        </form>
      )}
      {error && <p role="alert" className="mt-2 text-sm text-rose-600">{error}</p>}
    </Card>
  )
}

function defaultName() {
  const ua = navigator.userAgent
  const device = /Android/.test(ua) ? 'Android phone' : /iPhone|iPad/.test(ua) ? 'iPhone' : /Windows/.test(ua) ? 'Windows computer' : /Mac/.test(ua) ? 'Mac' : 'This device'
  return device
}
