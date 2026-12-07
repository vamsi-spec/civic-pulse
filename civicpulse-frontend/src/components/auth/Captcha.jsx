import { useEffect, useState } from 'react'
import { RefreshCw } from 'lucide-react'
import { getCaptcha } from '../../services/govAuth'
import { isLive } from '../../services/api'
import { useLang } from '../../i18n'

// Visible captcha, as on government portals. The same challenge can be answered from the picture or, for screen
// readers and anyone who cannot read it, as a text question (GIGW / WCAG 2.1). Each challenge works once: after a
// failed attempt the form passes the new challenge from the server in `fresh`.
// value: { captchaId, captcha } — spread it into the request body.
export default function Captcha({ value, onChange, fresh }) {
  const { t } = useLang()
  const [c, setC] = useState(null)
  const [textMode, setTextMode] = useState(false)
  const [error, setError] = useState('')

  const load = async () => {
    setError('')
    try { use(await getCaptcha()) } catch (err) { setError(err.message) }
  }
  const use = (next) => { setC(next); onChange({ captchaId: next.id, captcha: '' }) }
  useEffect(() => { if (isLive) load() }, []) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (fresh) use(fresh) }, [fresh]) // eslint-disable-line react-hooks/exhaustive-deps

  if (!isLive) return null // the demo website without a server has nothing to check against
  if (c && c.required === false) return null
  return (
    <fieldset className="rounded-lg border border-line p-3">
      <legend className="px-1 text-xs font-semibold text-slate-600">{t('Security check')}</legend>
      {!c ? <p className="text-sm text-slate-500">{error || t('Loading…')}</p> : (
        <div className="space-y-2">
          {!textMode ? (
            <div className="flex items-center gap-2">
              <img src={c.image} alt={t('Security code picture. If you cannot read it, choose “Answer a question instead”.')} className="h-14 w-[180px] rounded border border-line bg-slate-50" />
              <button type="button" className="btn-ghost p-2" onClick={load} aria-label={t('New picture')} title={t('New picture')}><RefreshCw className="h-4 w-4" /></button>
            </div>
          ) : (
            <p className="text-sm text-navy-900" id="captcha-question">{c.question}</p>
          )}
          <input className="input" autoComplete="off" spellCheck={false} required maxLength={textMode ? 3 : 8}
            inputMode={textMode ? 'numeric' : 'text'} aria-describedby={textMode ? 'captcha-question' : undefined}
            aria-label={t(textMode ? 'Answer' : 'Type the characters in the picture')}
            placeholder={t(textMode ? 'Answer' : 'Type the characters in the picture')}
            value={value?.captcha ?? ''} onChange={(e) => onChange({ captchaId: c.id, captcha: e.target.value })} />
          <button type="button" className="text-xs text-teal-700 underline" onClick={() => { setTextMode(!textMode); onChange({ captchaId: c.id, captcha: '' }) }}>
            {t(textMode ? 'Show the picture instead' : 'Answer a question instead')}
          </button>
        </div>
      )}
    </fieldset>
  )
}
