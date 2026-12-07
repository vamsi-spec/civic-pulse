import { Languages } from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { apiPatch, isLive } from '../services/api'
import { LANGUAGES, useLang } from './index.jsx'

// English ⇄ తెలుగు. A signed-in user's choice is saved to their profile (SMS use it too).
export default function LanguageSwitch({ className = '' }) {
  const { lang, setLang } = useLang()
  const { user } = useAuth()
  const other = LANGUAGES.find((l) => l.code !== lang)
  const change = () => {
    setLang(other.code)
    if (isLive && user) apiPatch('/api/auth/me/', { language: other.code }).catch(() => {})
  }
  return (
    <button type="button" onClick={change} className={`btn-ghost px-2.5 py-1.5 text-sm ${className}`}
      aria-label={`${other.label} – ${other.code === 'te' ? 'Switch to Telugu' : 'Switch to English'}`} lang={other.code}>
      <Languages className="h-4 w-4" aria-hidden="true" />{other.label}
    </button>
  )
}
