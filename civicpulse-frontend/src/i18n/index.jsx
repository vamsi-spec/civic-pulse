// Interface languages (production phase P5): English and Telugu.
// English text is the key: t('Track a Complaint'), t('Due {when}', { when }). A phrase with no Telugu yet falls back
// to English, so pages can be translated one at a time. Telugu phrases live in te.js.
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import te from './te'

const KEY = 'civicpulse.lang'
export const LANGUAGES = [{ code: 'en', label: 'English' }, { code: 'te', label: 'తెలుగు' }]

let current = (() => {
  try { return localStorage.getItem(KEY) === 'te' ? 'te' : 'en' } catch { return 'en' }
})()
let notify = null

export const getLang = () => current
// true once the person has picked a language on this device (then it wins over the saved profile)
export const hasChosenLanguage = () => { try { return localStorage.getItem(KEY) !== null } catch { return false } }

export function t(text, vars) {
  if (typeof text !== 'string') return text
  let out = (current === 'te' && te[text]) || text
  if (vars) out = out.replace(/\{(\w+)\}/g, (m, k) => (k in vars ? String(vars[k]) : m))
  return out
}

// Change the language from outside React (e.g. after sign-in, from the user's saved preference).
export function changeLanguage(code) {
  const next = code === 'te' ? 'te' : 'en'
  current = next
  try { localStorage.setItem(KEY, next) } catch { /* storage unavailable */ }
  if (notify) notify(next)
}

const LangContext = createContext({ lang: current, setLang: changeLanguage, t })

export function LanguageProvider({ children }) {
  const [lang, setLangState] = useState(current)
  useEffect(() => {
    notify = setLangState
    return () => { notify = null }
  }, [])
  useEffect(() => { document.documentElement.lang = lang }, [lang])
  const setLang = useCallback((code) => changeLanguage(code), [])
  // a new t on every change makes every page that uses it render again in the new language
  const value = useMemo(() => ({ lang, setLang, t: (s, v) => t(s, v) }), [lang, setLang])
  return <LangContext.Provider value={value}>{children}</LangContext.Provider>
}

export const useLang = () => useContext(LangContext)
