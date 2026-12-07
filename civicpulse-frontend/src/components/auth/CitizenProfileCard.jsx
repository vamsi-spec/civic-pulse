import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { BadgeCheck, IdCard, MailCheck, UserRound } from 'lucide-react'
import Card from '../ui/Card'
import Badge from '../ui/Badge'
import CitizenDetails, { EMPTY_DETAILS } from './CitizenDetails'
import { aadhaarStatus, getMyProfile, saveMyProfile, sendEmailCode, startAadhaar, verifyEmailCode } from '../../services/govAuth'
import { useToast } from '../../context/ToastContext'
import { changeLanguage, useLang } from '../../i18n'

// A citizen's registration details on the account page: edit them, confirm the email address with a code, and
// (once GVMC has connected DigiLocker) verify Aadhaar. Citizens who registered before the full form existed are
// sent here to complete it.
export default function CitizenProfileCard({ onSaved }) {
  const { t } = useLang()
  const toast = useToast()
  const [params] = useSearchParams()
  const [profile, setProfile] = useState(null)
  const [form, setForm] = useState(EMPTY_DETAILS)
  const [errors, setErrors] = useState({})
  const [busy, setBusy] = useState(false)
  const load = async () => {
    const p = await getMyProfile()
    setProfile(p)
    setForm({ name: p.name, gender: p.gender, address: p.address, locality: p.locality, pincode: p.pincode, ward: p.ward ?? '', email: p.email, language: p.language })
  }
  useEffect(() => { load().catch(() => {}) }, [])

  const save = async (e) => {
    e.preventDefault()
    setBusy(true); setErrors({})
    try {
      const p = await saveMyProfile({ ...form, ward: form.ward || null })
      setProfile((old) => ({ ...old, ...p }))
      changeLanguage(form.language)
      toast(t('Your details are saved'))
      await onSaved?.()
    } catch (err) {
      if (err.body && typeof err.body === 'object' && !err.body.detail) setErrors(err.body)
      else toast(err.message, 'error')
    } finally { setBusy(false) }
  }

  if (!profile) return <Card title={t('Your details')}><p className="text-sm text-slate-500">{t('Loading…')}</p></Card>
  return (
    <>
      <Card title={<span className="flex items-center gap-2"><UserRound className="h-4 w-4" />{t('Your details')}</span>}
        subtitle={t('Signed in with {phone}', { phone: profile.phone })}
        action={profile.complete ? <Badge tone="resolved">{t('Complete')}</Badge> : <Badge tone="high">{t('Incomplete')}</Badge>}>
        <form className="space-y-3" onSubmit={save}>
          <CitizenDetails value={form} onChange={setForm} errors={errors} showEmail={false} />
          <button className="btn-primary py-2" disabled={busy}>{t(busy ? 'Saving…' : 'Save details')}</button>
        </form>
      </Card>
      <EmailCard profile={profile} onChange={load} />
      <AadhaarCard result={params.get('aadhaar')} />
    </>
  )
}

function EmailCard({ profile, onChange }) {
  const { t } = useLang()
  const toast = useToast()
  const [email, setEmail] = useState(profile.email)
  const [sent, setSent] = useState(null)
  const [code, setCode] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const send = async (e) => {
    e.preventDefault(); setBusy(true); setError('')
    try { setSent(await sendEmailCode(email)); setCode('') } catch (err) { setError(err.body?.email?.[0] ?? err.message) } finally { setBusy(false) }
  }
  const verify = async (e) => {
    e.preventDefault(); setBusy(true); setError('')
    try { await verifyEmailCode(code); setSent(null); toast(t('Email address confirmed')); await onChange() } catch (err) { setError(err.message) } finally { setBusy(false) }
  }
  return (
    <Card title={<span className="flex items-center gap-2"><MailCheck className="h-4 w-4" />{t('Email (optional)')}</span>}
      subtitle={t('For updates by email as well as SMS')}
      action={profile.email ? <Badge tone={profile.emailVerified ? 'resolved' : 'medium'}>{t(profile.emailVerified ? 'Confirmed' : 'Not confirmed')}</Badge> : null}>
      {!sent ? (
        <form className="flex flex-wrap gap-2" onSubmit={send}>
          <input className="input min-w-[14rem] flex-1" type="email" required autoComplete="email" aria-label={t('Email')} value={email} onChange={(e) => setEmail(e.target.value)} />
          <button className="btn-outline py-2" disabled={busy || (email === profile.email && profile.emailVerified)}>{t(busy ? 'Sending…' : 'Send confirmation code')}</button>
        </form>
      ) : (
        <form className="space-y-2" onSubmit={verify}>
          <p className="text-sm text-slate-600">{t('We emailed a 6-digit code to {email}. It is valid for 15 minutes.', { email: sent.email })}</p>
          {sent.devCode && <p className="rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-900">{t('Development server: the code is')} <strong className="font-mono">{sent.devCode}</strong></p>}
          <div className="flex gap-2">
            <input className="input w-36 text-center tracking-widest" inputMode="numeric" maxLength={6} required aria-label={t('Email code')} value={code} onChange={(e) => setCode(e.target.value)} />
            <button className="btn-primary py-2" disabled={busy || code.length !== 6}>{t('Confirm')}</button>
            <button type="button" className="btn-ghost py-2" onClick={() => setSent(null)}>{t('Back')}</button>
          </div>
        </form>
      )}
      {error && <p role="alert" className="mt-2 text-sm text-rose-600">{error}</p>}
    </Card>
  )
}

const AADHAAR_RESULT = {
  ok: 'Aadhaar verified through DigiLocker.',
  cancelled: 'Aadhaar verification was cancelled.',
  failed: 'DigiLocker could not be reached. Please try again later.',
  expired: 'The verification took too long. Please start again.',
  'no-aadhaar': 'Your DigiLocker account is not linked to Aadhaar.',
}

function AadhaarCard({ result }) {
  const { t } = useLang()
  const [status, setStatus] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => { aadhaarStatus().then(setStatus).catch(() => setStatus(null)) }, [])
  if (!status) return null
  return (
    <Card title={<span className="flex items-center gap-2"><IdCard className="h-4 w-4" />{t('Aadhaar verification (optional)')}</span>}
      subtitle={t('Not needed to report problems. It only adds a “verified” mark to your account.')}
      action={status.verified ? <Badge tone="resolved"><BadgeCheck className="mr-1 inline h-3 w-3" />{t('Verified')}</Badge> : null}>
      {result && AADHAAR_RESULT[result] && <p role="status" className={`mb-3 rounded-lg px-3 py-2 text-sm ${result === 'ok' ? 'bg-emerald-50 text-emerald-800' : 'bg-amber-50 text-amber-900'}`}>{t(AADHAAR_RESULT[result])}</p>}
      {status.verified ? (
        <p className="text-sm text-slate-600">{t('Verified on {date}', { date: new Date(status.verifiedAt).toLocaleDateString('en-IN') })}{status.masked ? ` · ${status.masked}` : ''}</p>
      ) : status.enabled ? (
        <>
          <p className="mb-3 text-sm text-slate-600">{t('You sign in to DigiLocker (the Government of India service) and agree to share. CivicPulse never sees or stores your Aadhaar number.')}</p>
          <button type="button" className="btn-outline py-2" disabled={busy} onClick={async () => { setBusy(true); try { await startAadhaar() } catch (err) { setError(err.message); setBusy(false) } }}>{t('Verify with DigiLocker')}</button>
        </>
      ) : (
        <p className="text-sm text-slate-500">{t('Aadhaar verification through DigiLocker will be available once GVMC connects it.')}</p>
      )}
      {error && <p role="alert" className="mt-2 text-sm text-rose-600">{error}</p>}
    </Card>
  )
}
