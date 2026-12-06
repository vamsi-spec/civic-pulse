// A figure with its label. Colour is reserved for meaning: the tone tints only the small icon.
const TONES = { navy: 'text-slate-400', amber: 'text-amber-600', green: 'text-emerald-600', red: 'text-rose-600', violet: 'text-violet-600', teal: 'text-teal-600' }

export default function StatCard({ label, value, icon: Icon, tone = 'navy', hint, trend }) {
  return (
    <div className="card px-4 py-3.5">
      <p className="flex items-center gap-1.5 text-sm text-muted">{Icon && <Icon className={`h-4 w-4 ${TONES[tone]}`} />}{label}</p>
      <p className="mt-1 text-[1.75rem] font-bold leading-tight text-navy-900 tabular-nums">{value}</p>
      {(hint || trend) && (
        <p className="mt-0.5 text-xs text-muted">
          {trend && <span className={trend.startsWith('-') ? 'font-semibold text-emerald-700' : 'font-semibold text-rose-700'}>{trend} </span>}
          {hint}
        </p>
      )}
    </div>
  )
}
