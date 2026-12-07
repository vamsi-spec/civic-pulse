import { useState } from 'react'
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { AlertCircle, ArrowLeft, BadgeCheck, Lock, Smartphone, UserRound } from 'lucide-react'
import Logo from '../../components/ui/Logo'
import { useAuth } from '../../context/AuthContext'
import { isLive } from '../../services/api'
import { getPrivacyInfo } from '../../services/privacyService'
import { useData } from '../../hooks'
import { useLang } from '../../i18n'
import LanguageSwitch from '../../i18n/LanguageSwitch'
import SecondStep from '../../components/auth/SecondStep'
import Captcha from '../../components/auth/Captcha'
import CitizenDetails, { EMPTY_DETAILS } from '../../components/auth/CitizenDetails'

// Government-portal style sign-in (GVMC):
//   Citizens  - Sign in: mobile number + captcha -> SMS code.  Register: details + captcha -> SMS code.
//   Officials - registered mobile number, employee ID or email + password + captcha -> second step
//               (SMS code to the registered mobile, passkey or authenticator app).
// Nothing is pre-filled. On the demo website without a server (static demo), the forms behave the same way but
// nothing is checked; the demo accounts are listed in docs/demo-script.md.
const DEMO_ROLES = ['officer', 'field', 'reviewer', 'commissioner', 'admin']

function Alert({ children }) {
  return <p role="alert" className="flex items-start gap-2 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700"><AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />{children}</p>
}

export default function Login() {
  const { t } = useLang()
  const location = useLocation()
  const [params] = useSearchParams()
  const [tab, setTab] = useState(params.get('as') === 'official' || location.state?.email ? 'official' : 'citizen')
  const next = location.state?.from?.pathname ?? '/app/home'
  const notice = location.state?.notice

  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      <div className="hidden flex-col justify-between bg-teal-700 p-12 text-white lg:flex">
        <Logo light size="lg" />
        <div>
          <p className="text-sm font-semibold uppercase tracking-wide text-teal-100">{t('Greater Visakhapatnam Municipal Corporation')}</p>
          <h1 className="mt-2 max-w-md text-3xl font-bold leading-tight text-white">{t('Municipal grievance intelligence for Visakhapatnam')}</h1>
          <p className="mt-4 max-w-md leading-relaxed text-teal-100">{t('Citizens: register once with your mobile number to report problems and follow them. GVMC staff: sign in with your registered mobile number or employee ID.')}</p>
        </div>
        <p className="text-sm text-teal-100">{t('Authorised users only. Every action is recorded.')} <Link to="/privacy" className="underline">{t('Privacy notice')}</Link></p>
      </div>

      <div className="flex flex-col justify-center px-6 py-10 sm:px-12">
        <div className="mx-auto w-full max-w-lg">
          <div className="mb-6 flex items-center justify-between"><Link to="/" className="inline-flex items-center gap-1.5 text-sm text-muted hover:text-navy-900"><ArrowLeft className="h-4 w-4" />{t('Back to home')}</Link><LanguageSwitch /></div>
          <div className="mb-6 lg:hidden"><Logo /></div>

          <div role="tablist" aria-label={t('Who is signing in')} className="grid grid-cols-2 rounded-lg border border-line bg-slate-50 p-1 text-sm font-semibold">
            {[['citizen', 'Citizens', UserRound], ['official', 'GVMC officials', BadgeCheck]].map(([key, label, Icon]) => (
              <button key={key} role="tab" type="button" aria-selected={tab === key} onClick={() => setTab(key)}
                className={`flex items-center justify-center gap-2 rounded-md py-2 ${tab === key ? 'bg-white text-navy-900 shadow-sm' : 'text-slate-600 hover:text-navy-900'}`}>
                <Icon className="h-4 w-4" />{t(label)}
              </button>
            ))}
          </div>
          {notice && <p role="status" className="mt-4 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800">{notice}</p>}
          {tab === 'citizen' ? <CitizenPanel next={next} /> : <OfficialSignIn next={next} initialId={location.state?.email ?? ''} />}
        </div>
      </div>
    </div>
  )
}

// ------------------------------------------------------------------ GVMC officials
function OfficialSignIn({ next, initialId }) {
  const { login } = useAuth()
  const { t } = useLang()
  const navigate = useNavigate()
  const [identifier, setIdentifier] = useState(initialId)
  const [password, setPassword] = useState('')
  const [cap, setCap] = useState(null)
  const [freshCaptcha, setFreshCaptcha] = useState(null)
  const [capKey, setCapKey] = useState(0) // a new challenge after any failed try (each works once)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [second, setSecond] = useState(null) // { ticket, methods, phone }

  const submit = async (e) => {
    e.preventDefault()
    if (!isLive) { // static demo: the role comes from the demo account name, nothing is checked
      const role = DEMO_ROLES.find((r) => identifier.toLowerCase().includes(r))
      if (!role) { setError(t('Demo website: use one of the demo accounts from the demo guide, e.g. demo.officer@civicpulse.in.')); return }
      await login(role); navigate('/app/home'); return
    }
    setBusy(true); setError('')
    try {
      const res = await login({ identifier, password, ...cap })
      if (res?.mfaRequired) { setSecond({ ticket: res.mfaTicket, methods: res.methods ?? ['totp'], phone: res.phone, email: res.email }); return }
      navigate(next, { replace: true })
    } catch (err) {
      setError(err.message)
      if (err.body?.captcha) setFreshCaptcha(err.body.captcha)
      else setCapKey((k) => k + 1)
    } finally { setBusy(false) }
  }
  const afterSecondStep = (res) => {
    if (res?.recoveryCodeUsed) navigate('/app/account', { replace: true, state: { recoveryCodeUsed: res.recoveryCodesLeft } })
    else navigate(next, { replace: true })
  }

  if (second) {
    return <SecondStep ticket={second.ticket} methods={second.methods} phone={second.phone} email={second.email} onDone={afterSecondStep}
      onBack={() => { setSecond(null); setError(''); setPassword('') }} onExpired={() => setSecond(null)} />
  }
  return (
    <form className="mt-6 space-y-3" onSubmit={submit}>
      <h1 className="text-2xl font-bold text-navy-900">{t('Sign in: GVMC officials')}</h1>
      <p className="text-sm text-muted">{t('Use your registered mobile number, employee ID or official email, and your password. A code is then sent to your registered mobile.')}</p>
      <label className="block text-sm font-medium text-navy-900">{t('Mobile number / Employee ID / Email')}
        <span className="relative mt-1 block">
          <UserRound className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input className="input pl-9" autoComplete="username" required value={identifier} onChange={(e) => setIdentifier(e.target.value)} />
        </span>
      </label>
      <label className="block text-sm font-medium text-navy-900">{t('Password')}
        <span className="relative mt-1 block">
          <Lock className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input className="input pl-9" type="password" autoComplete="current-password" required={isLive} value={password} onChange={(e) => setPassword(e.target.value)} />
        </span>
      </label>
      <Captcha key={capKey} value={cap} onChange={setCap} fresh={freshCaptcha} />
      {error && <Alert>{error}</Alert>}
      <button type="submit" disabled={busy} className="btn-primary w-full py-3 disabled:opacity-60">{t(busy ? 'Signing in…' : 'Sign in')}</button>
      {isLive && <p className="text-right text-sm"><Link to="/account/forgot" className="text-teal-700 hover:underline">{t('Forgot password?')}</Link></p>}
    </form>
  )
}

// ------------------------------------------------------------------ citizens
function CitizenPanel({ next }) {
  const { t } = useLang()
  const [mode, setMode] = useState('login')
  const [phone, setPhone] = useState('')
  return (
    <div className="mt-6">
      <div className="flex gap-4 border-b border-line text-sm font-semibold">
        {[['login', 'Sign in'], ['register', 'New user? Register']].map(([key, label]) => (
          <button key={key} type="button" onClick={() => setMode(key)} aria-pressed={mode === key}
            className={`-mb-px border-b-2 pb-2 ${mode === key ? 'border-teal-600 text-teal-700' : 'border-transparent text-slate-500 hover:text-navy-900'}`}>{t(label)}</button>
        ))}
      </div>
      <MobileOtp key={mode} mode={mode} next={next} phone={phone} setPhone={setPhone} onSwitch={(m) => setMode(m)} />
    </div>
  )
}

function MobileOtp({ mode, next, phone, setPhone, onSwitch }) {
  const { requestOtp, verifyOtp, login } = useAuth()
  const { t, lang } = useLang()
  const navigate = useNavigate()
  const privacy = useData(getPrivacyInfo)
  const register = mode === 'register'
  const [details, setDetails] = useState({ ...EMPTY_DETAILS, language: lang })
  const [fieldErrors, setFieldErrors] = useState({})
  const [agreed, setAgreed] = useState(false)
  const [cap, setCap] = useState(null)
  const [freshCaptcha, setFreshCaptcha] = useState(null)
  const [capKey, setCapKey] = useState(0) // a new challenge after any failed try (each works once)
  const [sent, setSent] = useState(null)
  const [code, setCode] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const send = async (e) => {
    e?.preventDefault()
    setBusy(true); setError('')
    try {
      if (!isLive) { setSent({ phone, devCode: '123456' }); return }
      setSent(await requestOtp(phone, register ? details.language : lang, cap ?? {}))
      setCode('')
    } catch (err) {
      setError(err.message)
      if (err.body?.captcha) setFreshCaptcha(err.body.captcha)
      else setCapKey((k) => k + 1)
    } finally { setBusy(false) }
  }
  const check = async (e) => {
    e.preventDefault()
    setBusy(true); setError(''); setFieldErrors({})
    try {
      if (!isLive) { await login('citizen'); navigate('/app/home'); return }
      const extra = register ? { mode: 'register', profile: { ...details, ward: details.ward || null } } : { mode: 'login' }
      const res = await verifyOtp(phone, code, register || agreed ? privacy.data?.version : undefined, extra)
      navigate(res.profileRequired ? '/app/account' : next, { replace: true })
    } catch (err) {
      if (err.body?.profile) { setFieldErrors(err.body.profile); setSent(null) }
      if (err.body?.code === 'not_registered') { onSwitch('register'); return }
      if (err.body?.code === 'already_registered') { onSwitch('login'); return }
      setError(err.message)
    } finally { setBusy(false) }
  }

  const digits = phone.replace(/\D/g, '')
  return (
    <div className="mt-4 space-y-3">
      <h1 className="text-2xl font-bold text-navy-900">{t(register ? 'Register as a citizen' : 'Sign in: citizens')}</h1>
      <p className="text-sm text-muted">{t(register
        ? 'Fill in your details. We send a 6-digit code to your mobile to confirm it is yours. Fields marked * are required.'
        : 'Enter your registered mobile number. We send a 6-digit code by SMS. No password needed.')}</p>
      {!sent ? (
        <form className="space-y-3" onSubmit={send}>
          {register && <CitizenDetails value={details} onChange={setDetails} errors={fieldErrors} />}
          <label className="block text-sm font-medium text-navy-900">{t('Mobile number')} <span className="text-rose-600">*</span>
            <span className="mt-1 flex gap-2">
              <span className="grid place-items-center rounded-lg border border-line bg-slate-50 px-3 text-sm text-slate-600">+91</span>
              <input className="input flex-1" type="tel" inputMode="numeric" autoComplete="tel-national" required placeholder="98480 12345"
                value={phone} onChange={(e) => setPhone(e.target.value)} />
            </span>
          </label>
          {register && (
            <label className="flex items-start gap-2 text-sm text-slate-700">
              <input type="checkbox" required className="mt-0.5 h-4 w-4 accent-teal-600" checked={agreed} onChange={(e) => setAgreed(e.target.checked)} />
              <span>{t('I have read the')} <Link to="/privacy" target="_blank" className="font-semibold text-teal-700 hover:underline">{t('privacy notice')}</Link> {t('and agree to GVMC using these details to handle my complaints.')}</span>
            </label>
          )}
          <Captcha key={capKey} value={cap} onChange={setCap} fresh={freshCaptcha} />
          {error && <Alert>{error}</Alert>}
          <button className="btn-teal w-full py-3" disabled={busy || digits.length < 10 || (register && !agreed)}>
            <Smartphone className="h-4 w-4" />{t(busy ? 'Sending…' : 'Send code to my mobile')}
          </button>
        </form>
      ) : (
        <form className="space-y-3" onSubmit={check}>
          <p className="text-sm text-slate-600">{t('Code sent to {phone}. It is valid for 5 minutes.', { phone: sent.phone })}</p>
          {sent.devCode && <p className="rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-900">{t('No SMS service is connected on this server yet, so the code is shown here:')} <strong className="font-mono">{sent.devCode}</strong></p>}
          {!register && <p className="text-xs text-muted">{t('If you confirmed an email address on your account, the same code is also sent there.')}</p>}
          <input className="input text-center text-lg tracking-[0.4em]" inputMode="numeric" autoComplete="one-time-code" autoFocus required maxLength={6}
            placeholder="000000" value={code} onChange={(e) => setCode(e.target.value)} aria-label={t('SMS code')} />
          {error && <Alert>{error}</Alert>}
          <div className="flex gap-2">
            <button className="btn-teal flex-1 py-2" disabled={busy || code.length !== 6}>{t(busy ? 'Checking…' : register ? 'Confirm and register' : 'Sign in')}</button>
            <button type="button" className="btn-ghost py-2 text-sm" onClick={() => { setSent(null); setError(''); setFreshCaptcha(null) }}>{t('Change number')}</button>
          </div>
        </form>
      )}
    </div>
  )
}
