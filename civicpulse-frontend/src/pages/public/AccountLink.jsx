import { useEffect, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { AlertCircle, ArrowLeft, CheckCircle2 } from 'lucide-react'
import Logo from '../../components/ui/Logo'
import { apiFetch, apiPost } from '../../services/api'

// Public account pages:
//   /account/forgot          ask for a password reset link
//   /account/setup?token=…   new staff choose their first password (link from the admin / email)
//   /account/reset?token=…   choose a new password with a reset link
export default function AccountLink({ mode }) {
  return (
    <div className="grid min-h-screen place-items-center bg-canvas px-5 py-10">
      <div className="w-full max-w-md">
        <Link to="/login" className="mb-6 inline-flex items-center gap-1.5 text-sm text-muted hover:text-navy-900"><ArrowLeft className="h-4 w-4" />Back to sign in</Link>
        <div className="card p-8">
          <Logo />
          {mode === 'forgot' ? <Forgot /> : <SetPassword mode={mode} />}
        </div>
      </div>
    </div>
  )
}

function Message({ tone = 'error', children }) {
  const Icon = tone === 'error' ? AlertCircle : CheckCircle2
  const cls = tone === 'error' ? 'border-rose-200 bg-rose-50 text-rose-700' : 'border-emerald-200 bg-emerald-50 text-emerald-800'
  return <p role={tone === 'error' ? 'alert' : 'status'} className={`flex items-start gap-2 rounded-lg border px-3 py-2 text-sm ${cls}`}><Icon className="mt-0.5 h-4 w-4 shrink-0" />{children}</p>
}

function Forgot() {
  const [email, setEmail] = useState('')
  const [sent, setSent] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const submit = async (e) => {
    e.preventDefault()
    setBusy(true); setError('')
    try { setSent((await apiPost('/api/auth/password/reset/', { email }, { auth: false })).detail) } catch (err) { setError(err.message) } finally { setBusy(false) }
  }
  return (
    <form className="mt-6 space-y-3" onSubmit={submit}>
      <h1 className="text-2xl font-bold text-navy-900">Forgot your password?</h1>
      <p className="text-sm text-muted">Enter your work email. We will send you a link to choose a new password.</p>
      <input className="input" type="email" autoComplete="username" required aria-label="Work email" placeholder="name@example.org" value={email} onChange={(e) => setEmail(e.target.value)} />
      {sent && <Message tone="ok">{sent}</Message>}
      {error && <Message>{error}</Message>}
      <button className="btn-primary w-full py-3" disabled={busy || !!sent}>{busy ? 'Sending…' : 'Send reset link'}</button>
      <p className="text-xs text-muted">Citizens sign in with their mobile number and do not need a password.</p>
    </form>
  )
}

function SetPassword({ mode }) {
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const token = params.get('token') ?? ''
  const [link, setLink] = useState(null)
  const [form, setForm] = useState({ password: '', repeat: '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    apiFetch(`/api/auth/password/set/?token=${encodeURIComponent(token)}`, { auth: false })
      .then(setLink).catch((err) => setLink({ valid: false, detail: err.message }))
  }, [token])

  const submit = async (e) => {
    e.preventDefault()
    setError('')
    if (form.password !== form.repeat) return setError('The two passwords are not the same.')
    setBusy(true)
    try {
      const res = await apiPost('/api/auth/password/set/', { token, password: form.password }, { auth: false })
      navigate('/login', { replace: true, state: { email: res.email, notice: res.detail } })
    } catch (err) { setError(err.message) } finally { setBusy(false) }
  }

  if (!link) return <p className="mt-6 text-sm text-muted">Checking your link…</p>
  if (!link.valid) return <div className="mt-6 space-y-3"><h1 className="text-2xl font-bold text-navy-900">Link not valid</h1><Message>{link.detail}</Message></div>
  return (
    <form className="mt-6 space-y-3" onSubmit={submit}>
      <h1 className="text-2xl font-bold text-navy-900">{mode === 'setup' ? `Welcome, ${link.name}` : 'Choose a new password'}</h1>
      <p className="text-sm text-muted">{mode === 'setup' ? 'Choose a password for your CivicPulse account' : 'For'} <strong>{link.email}</strong>.</p>
      <input className="input" type="password" autoComplete="new-password" required minLength={12} maxLength={128} aria-label="New password" placeholder="New password (at least 12 characters)" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
      <input className="input" type="password" autoComplete="new-password" required aria-label="New password again" placeholder="New password again" value={form.repeat} onChange={(e) => setForm({ ...form, repeat: e.target.value })} />
      {error && <Message>{error}</Message>}
      <button className="btn-primary w-full py-3" disabled={busy}>{busy ? 'Saving…' : 'Save password'}</button>
    </form>
  )
}
