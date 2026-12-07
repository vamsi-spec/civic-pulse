import { useEffect, useRef, useState } from 'react'
import { Fingerprint, ShieldCheck } from 'lucide-react'
import Modal from '../ui/Modal'
import { apiPost, setReauthHandler } from '../../services/api'
import { passkeysSupported, signWithPasskey } from '../../services/webauthn'
import { useLang } from '../../i18n'

// Auth plan A5: before an export, a staff change, a new passkey or deleting an account, the server asks the person
// to confirm who they are if they have not done so in the last few minutes. Staff: password + second step.
// Citizens: a new SMS code. After confirming, the original action carries on by itself.
export default function ReauthDialog() {
  const { t } = useLang()
  const [ask, setAsk] = useState(null) // { methods, needsSecondStep }
  const resolver = useRef(null)
  const [password, setPassword] = useState('')
  const [code, setCode] = useState('')
  const [useRecovery, setUseRecovery] = useState(false)
  const [sms, setSms] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    setReauthHandler((data) => new Promise((resolve) => {
      resolver.current = resolve
      setPassword(''); setCode(''); setSms(null); setError(''); setUseRecovery(false)
      setAsk({ methods: data.methods ?? ['password'], needsSecondStep: data.needsSecondStep })
    }))
    return () => setReauthHandler(null)
  }, [])

  const finish = (ok) => { resolver.current?.(ok); resolver.current = null; setAsk(null) }
  const send = async (body) => {
    setBusy(true); setError('')
    try { await apiPost('/api/auth/reauth/', body, { reauthed: true }); finish(true) } catch (err) { setError(err.message) } finally { setBusy(false) }
  }
  const withPasskey = async () => {
    setBusy(true); setError('')
    try {
      const options = await apiPost('/api/auth/reauth/options/', { method: 'passkey' })
      const credential = await signWithPasskey(options)
      await apiPost('/api/auth/reauth/', { password, credential }, { reauthed: true })
      finish(true)
    } catch (err) { setError(err.message) } finally { setBusy(false) }
  }
  const sendSms = async () => {
    setBusy(true); setError('')
    const method = ask.methods.includes('password') && ask.methods.includes('email') ? 'email' : 'sms' // staff: email first
    try { setSms(await apiPost('/api/auth/reauth/options/', { method })) } catch (err) { setError(err.message) } finally { setBusy(false) }
  }

  if (!ask) return null
  const citizen = !ask.methods.includes('password') // citizens confirm with an SMS code only
  const passkey = ask.methods.includes('passkey') && passkeysSupported()
  const totp = ask.methods.includes('totp')
  const staffSms = (ask.methods.includes('email') || ask.methods.includes('sms')) && !citizen && !totp // a code we send
  const staffByEmail = staffSms && ask.methods.includes('email')
  return (
    <Modal open title={<span className="flex items-center gap-2"><ShieldCheck className="h-4 w-4" />{t('Confirm it is you')}</span>} onClose={() => finish(false)}>
      {citizen ? (
        <form className="space-y-3 text-sm" onSubmit={(e) => { e.preventDefault(); send({ smsCode: code }) }}>
          <p className="text-slate-600">{t('For your security, we send a new code to your mobile number before this.')}</p>
          {!sms ? (
            <button type="button" className="btn-primary w-full py-2" disabled={busy} onClick={sendSms} data-autofocus>{t(busy ? 'Sending…' : 'Send code')}</button>
          ) : (
            <>
              {sms.devCode && <p className="rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-900">{t('No SMS service is connected on this server yet, so the code is shown here:')} <strong className="font-mono">{sms.devCode}</strong></p>}
              <input className="input text-center text-lg tracking-[0.4em]" inputMode="numeric" autoComplete="one-time-code" required maxLength={6}
                placeholder="000000" value={code} onChange={(e) => setCode(e.target.value)} aria-label={t('SMS code')} data-autofocus />
              <button className="btn-primary w-full py-2" disabled={busy || code.length !== 6}>{t(busy ? 'Checking…' : 'Confirm')}</button>
            </>
          )}
          {error && <p role="alert" className="text-rose-600">{error}</p>}
        </form>
      ) : (
        <form className="space-y-3 text-sm" onSubmit={(e) => { e.preventDefault(); send(useRecovery ? { password, recoveryCode: code } : staffSms ? { password, smsCode: code } : { password, code }) }}>
          <p className="text-slate-600">{t('For your security, enter your password again before this.')}</p>
          <input className="input" type="password" autoComplete="current-password" required placeholder={t('Password')} aria-label={t('Password')}
            value={password} onChange={(e) => setPassword(e.target.value)} data-autofocus />
          {ask.needsSecondStep && passkey && !useRecovery && (
            <button type="button" className="btn-primary w-full py-2" disabled={busy || !password} onClick={withPasskey}>
              <Fingerprint className="h-4 w-4" />{t(busy ? 'Checking…' : 'Confirm with my passkey')}
            </button>
          )}
          {ask.needsSecondStep && staffSms && !useRecovery && !sms && (
            <button type="button" className="btn-outline w-full py-2" disabled={busy} onClick={sendSms}>{t(busy ? 'Sending…' : staffByEmail ? 'Send code to my email' : 'Send code to my mobile')}</button>
          )}
          {staffSms && sms?.devCode && <p className="rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-900">{t(staffByEmail ? 'No email service is connected for this address, so the code is shown here:' : 'No SMS service is connected on this server yet, so the code is shown here:')} <strong className="font-mono">{sms.devCode}</strong></p>}
          {staffSms && sms && !sms.devCode && <p className="text-xs text-slate-600">{t('Code sent to {phone}. It is valid for 5 minutes.', { phone: sms.email ?? sms.phone })}</p>}
          {ask.needsSecondStep && (totp || useRecovery || (staffSms && sms)) && (
            <input className="input text-center tracking-widest" autoComplete="one-time-code" required maxLength={useRecovery ? 13 : 7}
              placeholder={useRecovery ? 'XXXXX-XXXXX' : '000000'} value={code} onChange={(e) => setCode(e.target.value)}
              aria-label={t(useRecovery ? 'Recovery code' : 'Two-step sign-in code')} />
          )}
          {(!ask.needsSecondStep || totp || useRecovery || (staffSms && sms)) && (
            <button className="btn-primary w-full py-2" disabled={busy || !password || (ask.needsSecondStep && !code)}>{t(busy ? 'Checking…' : 'Confirm')}</button>
          )}
          {ask.needsSecondStep && !useRecovery && <button type="button" className="text-xs text-teal-700 underline" onClick={() => { setUseRecovery(true); setCode('') }}>{t('Lost your phone? Use a recovery code')}</button>}
          {error && <p role="alert" className="text-rose-600">{error}</p>}
        </form>
      )}
    </Modal>
  )
}
