import { createContext, useCallback, useContext, useState } from 'react'
import { CheckCircle2, Info, TriangleAlert, X } from 'lucide-react'

const ToastContext = createContext(() => {})
const ICON = { success: CheckCircle2, info: Info, error: TriangleAlert }
const TONE = { success: 'text-emerald-600', info: 'text-sky-600', error: 'text-rose-600' }

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([])
  const toast = useCallback((message, type = 'success') => {
    const id = Math.random().toString(36).slice(2)
    setToasts((t) => [...t, { id, message, type }])
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), type === 'error' ? 8000 : 5000) // time to read (WCAG 2.2.1)
  }, [])
  return (
    <ToastContext.Provider value={toast}>
      {children}
      {/* announced by screen readers as they appear; errors interrupt, others wait their turn */}
      <div className="fixed bottom-5 right-5 z-[1000] space-y-2" role="status" aria-live="polite">
        {toasts.map((t) => {
          const Icon = ICON[t.type]
          return (
            <div key={t.id} className="card flex w-80 items-start gap-3 p-4 shadow-lg" role={t.type === 'error' ? 'alert' : undefined}>
              <Icon className={`mt-0.5 h-5 w-5 shrink-0 ${TONE[t.type]}`} aria-hidden="true" />
              <p className="flex-1 text-sm text-slate-700">{t.message}</p>
              <button onClick={() => setToasts((x) => x.filter((y) => y.id !== t.id))} className="text-slate-400 hover:text-slate-600" aria-label="Dismiss"><X className="h-4 w-4" /></button>
            </div>
          )
        })}
      </div>
    </ToastContext.Provider>
  )
}

export const useToast = () => useContext(ToastContext)
