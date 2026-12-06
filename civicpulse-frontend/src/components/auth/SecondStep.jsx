import { useState } from 'react'
import { AlertCircle, Fingerprint, KeyRound, LifeBuoy } from 'lucide-react'
import { useAuth } from '../../context/AuthContext'
import { passkeysSupported } from '../../services/webauthn'
import { useLang } from '../../i18n'

// Auth plan A4: the second step of staff sign-in, after the password was accepted.
// methods (from the server): 'passkey', 'totp', 'recovery' — the ones this account has set up.
export default function SecondStep({ ticket, methods = ['totp'], onDone, onBack, onExpired }) {
  const { t } = useLang()
  const { verifyMfa, verifyPasskey, verifyRecovery } = useAuth()
  const canPasskey = methods.includes('passkey') && passkeysSupported()
  const [mode, setMode] = useState(canPasskey ? 'passkey' : methods.includes('totp') ? 'totp' : 'recovery')
  const [code, setCode] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const run = async (fn) => {
    setBusy(true); setError('')
    try {
      const res = await fn()
      onDone(res)
    } catch (err) {
      setError(err.message)
      if (/expired/i.test(err.message) && !/request|passkey/i.test(err.message)) onExpired()
    } finally { setBusy(false) }
  }
  const submit = (e) => {
    e.preventDefault()
    if (mode === 'totp') run(() => verifyMfa(ticket, code))
    else run(() => verifyRecovery(ticket, code))
  }
  const switchTo = (m) => { setMode(m); setCode(''); setError('') }

  return (
    <div className="mt-6 space-y-3">
      {mode === 'passkey' && (
        <>
          <p className="text-sm text-slate-600">{t('Confirm it is you with your passkey: fingerprint, face or screen lock on this device.')}</p>
          <button type="button" className="btn-primary w-full py-3" disabled={busy} onClick={() => run(() => verifyPasskey(ticket))} autoFocus>
            <Fingerprint className="h-4 w-4" />{t(busy ? 'Checking…' : 'Use my passkey')}
          </button>
        </>
      )}
      {mode !== 'passkey' && (
        <form className="space-y-3" onSubmit={submit}>
          <p className="text-sm text-slate-600">{mode === 'totp'
            ? t('Open your authenticator app and enter the 6-digit code for CivicPulse.')
            : t('Enter one of your recovery codes (for example ABCDE-23456). Each code works once.')}</p>
          {mode === 'totp' ? (
            <input className="input text-center text-lg tracking-[0.4em]" inputMode="numeric" autoComplete="one-time-code" autoFocus required
              maxLength={7} placeholder="000000" value={code} onChange={(e) => setCode(e.target.value)} aria-label={t('Two-step sign-in code')} />
          ) : (
            <input className="input text-center font-mono text-lg uppercase tracking-widest" autoComplete="off" autoFocus required
              maxLength={13} placeholder="XXXXX-XXXXX" value={code} onChange={(e) => setCode(e.target.value)} aria-label={t('Recovery code')} />
          )}
          <button type="submit" disabled={busy || (mode === 'totp' ? code.replace(/\s/g, '').length !== 6 : code.replace(/[^0-9a-z]/gi, '').length !== 10)}
            className="btn-primary w-full py-3 disabled:opacity-60">{t(busy ? 'Checking…' : 'Continue')}</button>
        </form>
      )}
      {error && <p role="alert" className="flex items-start gap-2 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700"><AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />{error}</p>}
      <div className="flex flex-wrap justify-center gap-x-4 gap-y-1 text-sm">
        {mode !== 'passkey' && canPasskey && <button type="button" className="text-teal-700 underline" onClick={() => switchTo('passkey')}><Fingerprint className="mr-1 inline h-3.5 w-3.5" />{t('Use a passkey')}</button>}
        {mode !== 'totp' && methods.includes('totp') && <button type="button" className="text-teal-700 underline" onClick={() => switchTo('totp')}><KeyRound className="mr-1 inline h-3.5 w-3.5" />{t('Use the authenticator app')}</button>}
        {mode !== 'recovery' && <button type="button" className="text-teal-700 underline" onClick={() => switchTo('recovery')}><LifeBuoy className="mr-1 inline h-3.5 w-3.5" />{t('Lost your phone? Use a recovery code')}</button>}
      </div>
      <button type="button" className="btn-ghost w-full py-2 text-sm" onClick={onBack}>{t('Back')}</button>
    </div>
  )
}
