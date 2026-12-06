const STYLES = {
  high:     'bg-rose-50 text-rose-700 ring-rose-200',
  medium:   'bg-amber-50 text-amber-700 ring-amber-200',
  low:      'bg-emerald-50 text-emerald-700 ring-emerald-200',
  open:     'bg-sky-50 text-sky-700 ring-sky-200',
  progress: 'bg-violet-50 text-violet-700 ring-violet-200',
  resolved: 'bg-emerald-50 text-emerald-700 ring-emerald-200',
  overdue:  'bg-rose-50 text-rose-700 ring-rose-200',
  safety:   'bg-red-700 text-white ring-red-700',
  neutral:  'bg-slate-100 text-slate-700 ring-slate-200',
  teal:     'bg-teal-50 text-teal-800 ring-teal-200',
}

export default function Badge({ tone = 'neutral', children, className = '' }) {
  return (
    <span className={`inline-flex items-center gap-1 rounded px-2 py-0.5 text-xs font-semibold ring-1 ring-inset ${STYLES[tone]} ${className}`}>
      {children}
    </span>
  )
}
