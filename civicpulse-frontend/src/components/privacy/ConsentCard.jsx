import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ShieldCheck } from 'lucide-react'
import Card from '../ui/Card'
import { useData } from '../../hooks'
import { acceptPrivacy, getPrivacyInfo } from '../../services'
import { useLang } from '../../i18n'

// Shown when the person has not accepted the current privacy notice (first sign-in, or the notice changed).
export default function ConsentCard({ onDone }) {
  const { t } = useLang()
  const info = useData(getPrivacyInfo)
  const [ticked, setTicked] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const accept = async () => {
    setBusy(true); setError('')
    try { await acceptPrivacy(info.data.version); await onDone() } catch (err) { setError(err.message) } finally { setBusy(false) }
  }
  return (
    <Card title={<span className="flex items-center gap-2"><ShieldCheck className="h-4 w-4" />{t('Privacy notice')}</span>}
      subtitle={t('Please read how GVMC uses your personal data before you continue.')}>
      <p className="text-sm text-slate-700">{t('We use your mobile number and name only to handle your complaints and keep you informed. You can download or delete your data at any time.')}</p>
      <p className="mt-2"><Link to="/privacy" target="_blank" className="text-sm font-semibold text-teal-700 hover:underline">{t('Read the full privacy notice')}</Link></p>
      <label className="mt-4 flex items-start gap-2 text-sm text-slate-700">
        <input type="checkbox" className="mt-0.5 h-4 w-4 accent-teal-600" checked={ticked} onChange={(e) => setTicked(e.target.checked)} />
        {t('I have read the privacy notice and agree to GVMC using my data as described.')}
      </label>
      {error && <p role="alert" className="mt-2 text-sm text-rose-600">{error}</p>}
      <button className="btn-primary mt-4 py-2" disabled={!ticked || busy || !info.data} onClick={accept}>{t('I agree')}</button>
    </Card>
  )
}
