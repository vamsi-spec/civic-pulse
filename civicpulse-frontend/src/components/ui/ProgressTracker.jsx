import { Check } from 'lucide-react'
import { useLang } from '../../i18n'

const STEPS = ['Submitted', 'Assigned', 'In Progress', 'Resolved', 'Closed']
const STEP_OF = { Open: 0, Assigned: 1, 'In Progress': 2, 'On Hold': 2, Reopened: 2, Resolved: 3, Closed: 4, Merged: 0 }

export default function ProgressTracker({ status }) {
  const { t } = useLang()
  const current = STEP_OF[status] ?? 0
  return (
    <div className="flex items-center">
      {STEPS.map((s, i) => {
        const done = i < current || status === 'Closed'
        const active = i === current && status !== 'Closed'
        return (
          <div key={s} className="flex flex-1 items-center last:flex-none">
            <div className="flex flex-col items-center">
              <span className={`grid h-7 w-7 place-items-center rounded-full text-xs font-bold ${done ? 'bg-teal-500 text-white' : active ? 'bg-navy-900 text-white ring-4 ring-navy-100' : 'bg-slate-100 text-slate-400'}`}>
                {done ? <Check className="h-4 w-4" /> : i + 1}
              </span>
              <span className={`mt-1.5 hidden whitespace-nowrap text-[11px] sm:block ${active ? 'font-semibold text-navy-900' : 'text-slate-500'}`}>{t(s === 'Closed' ? 'Verified' : s)}</span>
            </div>
            {i < STEPS.length - 1 && <div className={`mx-1 mb-5 h-0.5 flex-1 ${i < current || status === 'Closed' ? 'bg-teal-500' : 'bg-slate-200'}`} />}
          </div>
        )
      })}
    </div>
  )
}
