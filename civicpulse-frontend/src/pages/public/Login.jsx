import { useState } from 'react'
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { AlertCircle, ArrowLeft, Lock, Mail, Smartphone } from 'lucide-react'
import Logo from '../../components/ui/Logo'
import { roleList } from '../../config/roles'
import { useAuth } from '../../context/AuthContext'
import { isLive, isProduction } from '../../services/api'
import { getPrivacyInfo } from '../../services/privacyService'
import { useData } from '../../hooks'
import { useLang } from '../../i18n'
import LanguageSwitch from '../../i18n/LanguageSwitch'
import SecondStep from '../../components/auth/SecondStep'

// Pre-filled in live mode so the demo is quick to present (matches seed_demo's default). Set
// VITE_DEMO_PASSWORD to override it, or to an empty value for real use.
// Never pre-filled in a production build.
const DEMO_PASSWORD = isProduction ? '' : (import.meta.env.VITE_DEMO_PASSWORD ?? (import.meta.env.MODE === 'live' ? 'Demo@1234' : ''))
const demoEmail = (key) => `demo.${key}@civicpulse.in`

export default function Login() {
  const { login } = useAuth()
  const { t } = useLang()
  const navigate = useNavigate()
  const location = useLocation()
  const [params] = useSearchParams()
  const initial = roleList.some((r) => r.key === params.get('role')) ? params.get('role') : 'officer'
  const [selected, setSelected] = useState(initial)
  const [email, setEmail] = useState(location.state?.email ?? (isProduction ? '' : demoEmail(initial)))
  const [password, setPassword] = useState(isProduction ? '' : isLive ? DEMO_PASSWORD : 'demopassword')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [mfaTicket, setMfaTicket] = useState(null) // password accepted, waiting for the two-step code
  const [methods, setMethods] = useState([]) // second steps this account has (auth plan A4)
  const next = location.state?.from?.pathname ?? '/app/home'
  const notice = location.state?.notice

  const pick = (key) => {
    setSelected(key)
    setEmail(demoEmail(key))
    setError('')
  }

  const enter = async (key = selected) => {
    if (!isLive) {
      login(key)
      navigate('/app/home')
      return
    }
    setBusy(true)
    setError('')
    try {
      const res = await login({ email: isProduction || key === selected ? email : demoEmail(key), password })
      if (res?.mfaRequired) { setMfaTicket(res.mfaTicket); setMethods(res.methods ?? ['totp']); return }
      navigate(next, { replace: true })
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  const afterSecondStep = (res) => {
    if (res?.recoveryCodeUsed) navigate('/app/account', { replace: true, state: { recoveryCodeUsed: res.recoveryCodesLeft } })
    else navigate(next, { replace: true })
  }

  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      {/* Left panel */}
      <div className="hidden flex-col justify-between bg-teal-700 p-12 text-white lg:flex">
        <Logo light size="lg" />
        <div>
          <h1 className="max-w-md text-3xl font-bold leading-tight text-white">{t('Municipal grievance intelligence for Visakhapatnam')}</h1>
          <p className="mt-4 max-w-md leading-relaxed text-teal-100">{t('Complaints, field work, repair verification and planning for Visakhapatnam, in one place.')}</p>
          <dl className="mt-10 grid max-w-md grid-cols-3 border-t border-white/20 pt-6">
            {[['98', 'wards'], ['10', 'issue types'], ['6', 'roles']].map(([v, l]) => (
              <div key={l}><dt className="text-sm text-teal-100">{t(l)}</dt><dd className="text-2xl font-bold">{v}</dd></div>
            ))}
          </dl>
        </div>
        <p className="text-sm text-teal-100">{t('Authorised users only. Every action is recorded.')} <Link to="/privacy" className="underline">{t('Privacy notice')}</Link></p>
      </div>

      {/* Right panel */}
      <div className="flex flex-col justify-center px-6 py-10 sm:px-12">
        <div className="mx-auto w-full max-w-lg">
          <div className="mb-8 flex items-center justify-between"><Link to="/" className="inline-flex items-center gap-1.5 text-sm text-muted hover:text-navy-900"><ArrowLeft className="h-4 w-4" />{t('Back to home')}</Link><LanguageSwitch /></div>
          <div className="lg:hidden mb-6"><Logo /></div>
          <h1 className="text-3xl font-bold text-navy-900">{t('Sign in')}</h1>
          <p className="mt-1 text-muted">
            {t(isProduction ? 'Staff: use the email and password your administrator gave you. Citizens: sign in with your mobile number below.' : isLive ? 'Sign in with your CivicPulse account. Picking a role fills in its email.' : 'Choose your role to sign in.')}
          </p>

          {!isProduction && <div className="mt-6 grid grid-cols-2 gap-3 sm:grid-cols-3">
            {roleList.map((r) => (
              <button
                key={r.key}
                type="button"
                onClick={() => pick(r.key)}
                onDoubleClick={() => (isLive && !password ? pick(r.key) : enter(r.key))}
                className={`rounded-lg border p-4 text-left transition-colors ${selected === r.key ? 'border-teal-600 bg-teal-50 ring-1 ring-teal-600' : 'border-line bg-white hover:border-slate-400'}`}
              >
                <r.icon className={`h-6 w-6 ${selected === r.key ? 'text-teal-600' : 'text-navy-900'}`} />
                <p className="mt-3 text-sm font-semibold text-navy-900">{t(r.label)}</p>
                <p className="mt-0.5 text-[11px] leading-snug text-slate-500">{t(r.blurb)}</p>
              </button>
            ))}
          </div>}

          {notice && !mfaTicket && <p role="status" className="mt-4 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800">{notice}</p>}
          {mfaTicket ? (
            <SecondStep ticket={mfaTicket} methods={methods} onDone={afterSecondStep}
              onBack={() => { setMfaTicket(null); setError('') }} onExpired={() => setMfaTicket(null)} />
          ) : (
          <form className="mt-6 space-y-3" onSubmit={(e) => { e.preventDefault(); enter() }}>
            <label className="relative block">
              <span className="sr-only">{t('Email')}</span>
              <Mail className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
              <input className="input pl-9" type="email" autoComplete="username" readOnly={!isLive} required
                value={email} onChange={(e) => setEmail(e.target.value)} />
            </label>
            <label className="relative block">
              <span className="sr-only">{t('Password')}</span>
              <Lock className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
              <input className="input pl-9" type="password" autoComplete="current-password" readOnly={!isLive} required
                placeholder={t('Password')} value={password} onChange={(e) => setPassword(e.target.value)} />
            </label>
            {error && (
              <p role="alert" className="flex items-start gap-2 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />{error}
              </p>
            )}
            <button type="submit" disabled={busy} className="btn-primary w-full py-3 disabled:opacity-60">
              {busy ? t('Signing in…') : isProduction ? t('Sign in') : t('Sign in as {role}', { role: t(roleList.find((r) => r.key === selected).label) })}
            </button>
            {isLive && <p className="text-right text-sm"><Link to="/account/forgot" className="text-teal-700 hover:underline">{t('Forgot password?')}</Link></p>}
          </form>
          )}
          {isLive && !mfaTicket && <CitizenSignIn next={next} />}
        </div>
      </div>
    </div>
  )
}

// Citizens: mobile number + 6-digit SMS code, no password.
function CitizenSignIn({ next }) {
  const { requestOtp, verifyOtp } = useAuth()
  const { t, lang } = useLang()
  const navigate = useNavigate()
  const [open, setOpen] = useState(isProduction)
  const [phone, setPhone] = useState('')
  const [sent, setSent] = useState(null)
  const [code, setCode] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [agreed, setAgreed] = useState(false)
  const privacy = useData(getPrivacyInfo)

  const send = async (e) => {
    e?.preventDefault()
    setBusy(true); setError('')
    try { setSent(await requestOtp(phone, lang)); setCode('') } catch (err) { setError(err.message) } finally { setBusy(false) }
  }
  const check = async (e) => {
    e.preventDefault()
    setBusy(true); setError('')
    try {
      const res = await verifyOtp(phone, code, agreed ? privacy.data?.version : undefined)
      navigate(res.isNew ? '/app/account' : next, { replace: true })
    } catch (err) { setError(err.message) } finally { setBusy(false) }
  }

  if (!open) {
    return <p className="mt-8 border-t border-line pt-6 text-center text-sm text-muted">{t('Reporting a problem?')} <button type="button" className="font-semibold text-teal-700 hover:underline" onClick={() => setOpen(true)}>{t('Sign in with your mobile number')}</button></p>
  }
  return (
    <div className="mt-8 border-t border-line pt-6">
      <h2 className="flex items-center gap-2 font-semibold text-navy-900"><Smartphone className="h-4 w-4" />{t('Citizens: sign in with your mobile number')}</h2>
      <p className="mt-1 text-sm text-muted">{t('We send a 6-digit code by SMS. No password needed.')}</p>
      {!sent ? (
        <form className="mt-3 flex gap-2" onSubmit={send}>
          <span className="grid place-items-center rounded-lg border border-line bg-slate-50 px-3 text-sm text-slate-600">+91</span>
          <input className="input flex-1" type="tel" inputMode="numeric" autoComplete="tel-national" required placeholder="98480 12345"
            value={phone} onChange={(e) => setPhone(e.target.value)} aria-label={t('Mobile number')} />
          <button className="btn-teal whitespace-nowrap py-2" disabled={busy || !agreed || phone.replace(/\D/g, '').length < 10}>{t(busy ? 'Sending…' : 'Send code')}</button>
        </form>
      ) : null}
      {!sent ? (
        <label className="mt-3 flex items-start gap-2 text-sm text-slate-700">
          <input type="checkbox" className="mt-0.5 h-4 w-4 accent-teal-600" checked={agreed} onChange={(e) => setAgreed(e.target.checked)} />
          <span>{t('I have read the')} <Link to="/privacy" target="_blank" className="font-semibold text-teal-700 hover:underline">{t('privacy notice')}</Link> {t('and agree to GVMC using my mobile number and name to handle my complaints.')}</span>
        </label>
      ) : (
        <form className="mt-3 space-y-3" onSubmit={check}>
          <p className="text-sm text-slate-600">{t('Code sent to {phone}. It is valid for 5 minutes.', { phone: sent.phone })}</p>
          {sent.devCode && <p className="rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-900">{t('No SMS service is connected on this server yet, so the code is shown here:')} <strong className="font-mono">{sent.devCode}</strong></p>}
          <input className="input text-center text-lg tracking-[0.4em]" inputMode="numeric" autoComplete="one-time-code" autoFocus required maxLength={6}
            placeholder="000000" value={code} onChange={(e) => setCode(e.target.value)} aria-label={t('SMS code')} />
          <div className="flex gap-2">
            <button className="btn-teal flex-1 py-2" disabled={busy || code.length !== 6}>{t(busy ? 'Checking…' : 'Sign in')}</button>
            <button type="button" className="btn-ghost py-2 text-sm" disabled={busy} onClick={() => send()}>{t('Send again')}</button>
            <button type="button" className="btn-ghost py-2 text-sm" onClick={() => { setSent(null); setError('') }}>{t('Change number')}</button>
          </div>
        </form>
      )}
      {error && <p role="alert" className="mt-3 flex items-start gap-2 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700"><AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />{error}</p>}
    </div>
  )
}
