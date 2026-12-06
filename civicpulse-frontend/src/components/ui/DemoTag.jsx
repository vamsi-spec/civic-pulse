// Shown on every data view: the report requires synthetic data to be clearly labelled.
import { isProduction } from '../../services/api'

export default function DemoTag({ label = 'Demo data' }) {
  if (isProduction) return null // real data: nothing to label
  return (
    <span className="inline-flex items-center rounded border border-dashed border-slate-400 px-2 py-0.5 text-[11px] font-medium text-muted" title="All records on this screen are synthetic">
      {label}
    </span>
  )
}
