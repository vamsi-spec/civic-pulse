import { useState } from 'react'
import { AlertCircle, Fingerprint, KeyRound, LifeBuoy, Mail, MessageSquareText } from 'lucide-react'
import { apiPost } from '../../services/api'
import { useAuth } from '../../context/AuthContext'
import { passkeysSupported } from '../../services/webauthn'
import { useLang } from '../../i18n'

// Auth plan A4: the second step of staff sign-in, after the password was accepted.
// methods (from the server): 'passkey', 'totp', 'email', 'sms', 'recovery' — the ones this account can use.
// phone / email: where the code goes, masked. SMS and email codes are the same kind of code (smsCode).
export default function SecondStep({ ticket, methods = ['totp'], phone, email, onDone, onBack, onExpired }) {
  const { t } = useLang()
  const { verifyMfa, verifyPasskey, verifyRecovery, verifySms } = useAuth()
  const canPasskey = methods.includes('passkey') && passkeysSupported()
  const first = canPasskey ? 'passkey' : ['totp', 'email', 'sms'].find((m) => methods.includes(m)) ?? 'recovery'
  const [mode, setMode] = useState(first)
  const byCode = mode === 'sms' || mode === 'email' // a code we send
  const [smsSent, setSmsSent] = useState(null)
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
    else if (byCode) run(() => verifySms(ticket, code))
    else run(() => verifyRecovery(ticket, code))
  }
  const switchTo = (m) => { setMode(m); setCode(''); setError(''); setSmsSent(null) }
  const sendCode = async () => {
    setBusy(true); setError('')
    try { setSmsSent(await apiPost('/api/auth/login/sms/', { mfaTicket: ticket, channel: mode }, { auth: false })); setCode('') } catch (err) { setError(err.message) } finally { setBusy(false) }
  }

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
      {byCode && !smsSent && (
        <>
          <p className="text-sm text-slate-600">{mode === 'email'
            ? t('We send a 6-digit code to your official email {email}.', { email: email ?? '' })
            : t('We send a 6-digit code to your registered mobile {phone}.', { phone: phone ?? '' })}</p>
          <button type="button" className="btn-primary w-full py-3" disabled={busy} onClick={sendCode} autoFocus>
            {mode === 'email' ? <Mail className="h-4 w-4" /> : <MessageSquareText className="h-4 w-4" />}
            {t(busy ? 'Sending…' : mode === 'email' ? 'Send code to my email' : 'Send code to my mobile')}
          </button>
        </>
      )}
      {byCode && smsSent?.devCode && <p className="rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-900">{t(mode === 'email' ? 'No email service is connected for this address, so the code is shown here:' : 'No SMS service is connected on this server yet, so the code is shown here:')} <strong className="font-mono">{smsSent.devCode}</strong></p>}
      {mode !== 'passkey' && (!byCode || smsSent) && (
        <form className="space-y-3" onSubmit={submit}>
          <p className="text-sm text-slate-600">{mode === 'totp'
            ? t('Open your authenticator app and enter the 6-digit code for CivicPulse.')
            : byCode ? t('Code sent to {phone}. It is valid for 5 minutes.', { phone: smsSent.email ?? smsSent.phone })
              : t('Enter one of your recovery codes (for example ABCDE-23456). Each code works once.')}</p>
          {mode === 'totp' || byCode ? (
            <input className="input text-center text-lg tracking-[0.4em]" inputMode="numeric" autoComplete="one-time-code" autoFocus required
              maxLength={7} placeholder="000000" value={code} onChange={(e) => setCode(e.target.value)} aria-label={t('Two-step sign-in code')} />
          ) : (
            <input className="input text-center font-mono text-lg uppercase tracking-widest" autoComplete="off" autoFocus required
              maxLength={13} placeholder="XXXXX-XXXXX" value={code} onChange={(e) => setCode(e.target.value)} aria-label={t('Recovery code')} />
          )}
          <button type="submit" disabled={busy || (mode !== 'recovery' ? code.replace(/\s/g, '').length !== 6 : code.replace(/[^0-9a-z]/gi, '').length !== 10)}
            className="btn-primary w-full py-3 disabled:opacity-60">{t(busy ? 'Checking…' : 'Continue')}</button>
        </form>
      )}
      {error && <p role="alert" className="flex items-start gap-2 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700"><AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />{error}</p>}
      <div className="flex flex-wrap justify-center gap-x-4 gap-y-1 text-sm">
        {mode !== 'passkey' && canPasskey && <button type="button" className="text-teal-700 underline" onClick={() => switchTo('passkey')}><Fingerprint className="mr-1 inline h-3.5 w-3.5" />{t('Use a passkey')}</button>}
        {mode !== 'email' && methods.includes('email') && <button type="button" className="text-teal-700 underline" onClick={() => switchTo('email')}><Mail className="mr-1 inline h-3.5 w-3.5" />{t('Get a code by email')}</button>}
        {mode !== 'sms' && methods.includes('sms') && <button type="button" className="text-teal-700 underline" onClick={() => switchTo('sms')}><MessageSquareText className="mr-1 inline h-3.5 w-3.5" />{t('Get a code by SMS')}</button>}
        {mode !== 'totp' && methods.includes('totp') && <button type="button" className="text-teal-700 underline" onClick={() => switchTo('totp')}><KeyRound className="mr-1 inline h-3.5 w-3.5" />{t('Use the authenticator app')}</button>}
        {mode !== 'recovery' && <button type="button" className="text-teal-700 underline" onClick={() => switchTo('recovery')}><LifeBuoy className="mr-1 inline h-3.5 w-3.5" />{t('Lost your phone? Use a recovery code')}</button>}
      </div>
      <button type="button" className="btn-ghost w-full py-2 text-sm" onClick={onBack}>{t('Back')}</button>
    </div>
  )
}
