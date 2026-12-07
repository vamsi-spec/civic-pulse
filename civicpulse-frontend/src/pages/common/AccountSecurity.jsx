import { useEffect, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { KeyRound, ShieldCheck, Smartphone, UserCog } from 'lucide-react'
import PageHeader from '../../components/ui/PageHeader'
import Card from '../../components/ui/Card'
import Badge from '../../components/ui/Badge'
import { useAuth } from '../../context/AuthContext'
import { useToast } from '../../context/ToastContext'
import { apiFetch, apiGet, apiPost, isLive } from '../../services'
import NotificationPrefs from '../../components/workflow/NotificationPrefs'
import ConsentCard from '../../components/privacy/ConsentCard'
import YourDataCard from '../../components/privacy/YourDataCard'
import PasskeysCard from '../../components/auth/PasskeysCard'
import RecoveryCodesCard from '../../components/auth/RecoveryCodesCard'
import DevicesCard from '../../components/auth/DevicesCard'
import CitizenProfileCard from '../../components/auth/CitizenProfileCard'
import { changeLanguage, useLang } from '../../i18n'

// "Account & security": name and language, password, two-step sign-in, signing out everywhere.
// Users who must finish setting up their account (new password, required two-step sign-in, citizen name)
// are sent here first by RoleGuard.
export default function AccountSecurity() {
  const { user, signedIn, refreshUser, logout } = useAuth()
  const { t } = useLang()
  const navigate = useNavigate()
  const location = useLocation()
  const toast = useToast()
  const citizen = user.role === 'citizen'
  const mustFinish = user.mustChangePassword || user.mfaSetupRequired || user.privacyRequired || user.profileRequired || (citizen && !user.name)

  if (!isLive) {
    return (
      <div className="space-y-6">
        <PageHeader title={t('Account & security')} subtitle={t('Password and two-step sign-in')} icon={UserCog} />
        <Card><p className="text-sm text-slate-600">{t('Account settings are available when the app is connected to the CivicPulse server.')}</p></Card>
      </div>
    )
  }

  const done = async () => {
    const u = await refreshUser()
    if (u && !(u.mustChangePassword || u.mfaSetupRequired || u.privacyRequired || u.profileRequired || (u.role === 'citizen' && !u.name))) {
      toast(t('Your account is ready'))
      navigate('/app/home', { replace: true })
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader title={t('Account & security')} subtitle={t(citizen ? 'Your name, language and devices' : 'Your password, two-step sign-in and devices')} icon={UserCog} />
      {mustFinish && (
        <div role="alert" className="rounded-xl border border-amber-300 bg-amber-50 px-5 py-4 text-sm text-amber-900">
          <p className="font-semibold">{t('Finish setting up your account')}</p>
          <ul className="mt-1 list-disc pl-5">
            {citizen && !user.name && <li>{t('Tell us your name, so staff know who reported the problem.')}</li>}
            {user.mustChangePassword && <li>{t('Choose a new password.')}</li>}
            {user.mfaSetupRequired && <li>{t('Switch on two-step sign-in: it is required for your role.')}</li>}
            {user.privacyRequired && <li>{t('Read and accept the privacy notice.')}</li>}
            {user.profileRequired && <li>{t('Complete your registration details (address, PIN code, ward).')}</li>}
          </ul>
        </div>
      )}
      <div className="grid gap-6 xl:grid-cols-2">
        {user.privacyRequired && <ConsentCard onDone={done} />}
        {citizen ? <CitizenProfileCard onSaved={done} /> : <Profile user={user} onSaved={done} />}
        {!citizen && <PasswordCard user={user} signedIn={signedIn} onDone={done} />}
        {!citizen && <PasskeysCard onChanged={done} />}
        {!citizen && <TwoStep user={user} onDone={done} />}
        {!citizen && <RecoveryCodesCard hasSecondStep={Boolean(user.secondSteps?.passkeys || user.secondSteps?.authenticatorApp)}
          usedNotice={location.state?.recoveryCodeUsed} />}
        <NotificationPrefs citizen={citizen} />
        <DevicesCard onSignedOut={() => { logout(); navigate('/login') }} />
        <YourDataCard />
      </div>
    </div>
  )
}

function Profile({ user, onSaved }) {
  const toast = useToast()
  const { t } = useLang()
  const [name, setName] = useState(user.name ?? '')
  const [language, setLanguage] = useState(user.language ?? 'en')
  const [busy, setBusy] = useState(false)
  const save = async (e) => {
    e.preventDefault()
    setBusy(true)
    try {
      await apiFetch('/api/auth/me/', { method: 'PATCH', body: { name, language } })
      changeLanguage(language) // the screens follow the language chosen for messages
      toast(t('Saved'))
      await onSaved()
    } catch (err) { toast(err.message, 'error') } finally { setBusy(false) }
  }
  return (
    <Card title={t('Your details')} subtitle={user.role === 'citizen' ? t('Signed in with {phone}', { phone: user.phone }) : user.email}>
      <form className="space-y-3" onSubmit={save}>
        <label className="block text-sm"><span className="text-xs font-semibold text-slate-500">{t('Name')}</span>
          <input className="input mt-1" required maxLength={120} value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" /></label>
        <label className="block text-sm"><span className="text-xs font-semibold text-slate-500">{t('Language for screens and messages')}</span>
          <select className="input mt-1" value={language} onChange={(e) => setLanguage(e.target.value)}>
            <option value="en">English</option><option value="te">తెలుగు (Telugu)</option>
          </select></label>
        <button className="btn-primary py-2" disabled={busy || !name.trim()}>{t(busy ? 'Saving…' : 'Save')}</button>
      </form>
    </Card>
  )
}

function PasswordCard({ user, signedIn, onDone }) {
  const toast = useToast()
  const [form, setForm] = useState({ current: '', new: '', repeat: '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const submit = async (e) => {
    e.preventDefault()
    setError('')
    if (form.new !== form.repeat) return setError('The two new passwords are not the same.')
    setBusy(true)
    try {
      signedIn(await apiPost('/api/auth/password/change/', { current: form.current, new: form.new }))
      setForm({ current: '', new: '', repeat: '' })
      toast('Password changed. Other devices were signed out.')
      await onDone()
    } catch (err) { setError(err.message) } finally { setBusy(false) }
  }
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }))
  return (
    <Card title={<span className="flex items-center gap-2"><KeyRound className="h-4 w-4" />Password</span>}
      subtitle="At least 12 characters (a few words work well); not a common or leaked password, and not like your name or email">
      <form className="space-y-3" onSubmit={submit}>
        <input className="input" type="password" aria-label="Current password" placeholder="Current password" autoComplete="current-password" required value={form.current} onChange={set('current')} />
        <input className="input" type="password" aria-label="New password" placeholder="New password" autoComplete="new-password" required minLength={12} maxLength={128} value={form.new} onChange={set('new')} />
        <input className="input" type="password" aria-label="New password again" placeholder="New password again" autoComplete="new-password" required value={form.repeat} onChange={set('repeat')} />
        {error && <p role="alert" className="text-sm text-rose-600">{error}</p>}
        <button className="btn-primary py-2" disabled={busy}>{busy ? 'Changing…' : user.mustChangePassword ? 'Set new password' : 'Change password'}</button>
      </form>
    </Card>
  )
}

function TwoStep({ user, onDone }) {
  const toast = useToast()
  const [setup, setSetup] = useState(null)
  const [code, setCode] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => { apiGet('/api/auth/mfa/').then(setSetup).catch((err) => setError(err.message)) }, [user.mfaEnabled])

  const confirm = async (e) => {
    e.preventDefault()
    setBusy(true); setError('')
    try {
      await apiPost('/api/auth/mfa/', { code })
      setCode('')
      toast('Two-step sign-in is on')
      await onDone()
    } catch (err) { setError(err.message) } finally { setBusy(false) }
  }
  const switchOff = async () => {
    setBusy(true); setError('')
    try {
      await apiFetch('/api/auth/mfa/', { method: 'DELETE', body: { code } })
      setCode('')
      toast('Two-step sign-in is off')
      await onDone()
    } catch (err) { setError(err.message) } finally { setBusy(false) }
  }

  return (
    <Card title={<span className="flex items-center gap-2"><Smartphone className="h-4 w-4" />Authenticator app</span>}
      subtitle="A 6-digit code from an authenticator app on your phone, as well as your password"
      action={user.mfaEnabled ? <Badge tone="resolved">On</Badge> : <Badge tone={setup?.required ? 'high' : 'neutral'}>{setup?.required ? 'Required' : 'Off'}</Badge>}>
      {!setup ? <p className="text-sm text-slate-500">{error || 'Loading…'}</p> : user.mfaEnabled ? (
        <div className="space-y-3 text-sm text-slate-600">
          <p className="flex items-center gap-2 text-emerald-700"><ShieldCheck className="h-4 w-4" />Your account asks for a code at every sign-in.</p>
          {setup.required && !user.secondSteps?.passkeys ? <p>Your role needs a second step, so it stays on until you add a passkey. If you lose your phone, use a recovery code or ask an administrator.</p> : (
            <div className="flex flex-wrap items-center gap-2">
              <input className="input w-36" inputMode="numeric" aria-label="Current code from your authenticator app" placeholder="Current code" value={code} onChange={(e) => setCode(e.target.value)} />
              <button type="button" className="btn-outline py-2" disabled={busy || code.length < 6} onClick={switchOff}>Switch off</button>
            </div>
          )}
          {error && <p role="alert" className="text-rose-600">{error}</p>}
        </div>
      ) : (
        <form className="space-y-3 text-sm text-slate-600" onSubmit={confirm}>
          <ol className="list-decimal space-y-1 pl-5">
            <li>Install an authenticator app (Google Authenticator, Microsoft Authenticator or similar).</li>
            <li>In the app, add an account and scan this code, or type the key below.</li>
            <li>Enter the 6-digit code the app shows.</li>
          </ol>
          <div className="flex flex-wrap items-center gap-4">
            {setup.qrSvg
              ? <div className="h-40 w-40 rounded-lg bg-white p-1 ring-1 ring-slate-200 [&>svg]:h-full [&>svg]:w-full" aria-label="QR code for the authenticator app" dangerouslySetInnerHTML={{ __html: setup.qrSvg }} />
              : <p className="text-xs text-slate-500">(QR code not available: type the key instead.)</p>}
            <div>
              <p className="text-xs font-semibold text-slate-500">Key</p>
              <code className="mt-1 block break-all rounded bg-slate-100 px-2 py-1 font-mono text-xs text-navy-900">{setup.secret.match(/.{1,4}/g).join(' ')}</code>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <input className="input w-36" inputMode="numeric" autoComplete="one-time-code" aria-label="6-digit code from your authenticator app" placeholder="123456" required value={code} onChange={(e) => setCode(e.target.value)} />
            <button className="btn-primary py-2" disabled={busy || code.replace(/\s/g, '').length !== 6}>{busy ? 'Checking…' : 'Switch on'}</button>
          </div>
          {error && <p role="alert" className="text-rose-600">{error}</p>}
        </form>
      )}
    </Card>
  )
}
