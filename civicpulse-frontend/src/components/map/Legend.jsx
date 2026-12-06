import { RISK_FILL } from './CityMap'

export function CategoryLegend({ categories }) {
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-1.5">
      {categories.map((c) => (
        <span key={c.id} className="flex items-center gap-1.5 text-xs text-muted">
          <span className="h-2.5 w-2.5 rounded-full" style={{ background: c.color }} />{c.name}
        </span>
      ))}
    </div>
  )
}

export function RiskLegend() {
  return (
    <div className="flex gap-3 text-xs text-muted">
      {['High', 'Medium', 'Low'].map((l) => (
        <span key={l} className="flex items-center gap-1.5"><span className="h-2.5 w-4 rounded-sm ring-1 ring-black/10" style={{ background: RISK_FILL[l] }} />{l}</span>
      ))}
    </div>
  )
}
