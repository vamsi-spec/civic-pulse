import { Hammer } from 'lucide-react'
import PageHeader from '../../components/ui/PageHeader'
import Badge from '../../components/ui/Badge'

// Placeholder for screens that are built in later phases.
export default function ComingSoon({ page }) {
  const { label, icon, desc, phase } = page
  return (
    <div>
      <PageHeader title={label} subtitle={desc} icon={icon} actions={<Badge tone="teal">Arrives in Phase {phase}</Badge>} />
      <div className="card p-10 text-center">
        <div className="mx-auto grid h-14 w-14 place-items-center rounded-2xl bg-amber-50 text-amber-600"><Hammer className="h-6 w-6" /></div>
        <h2 className="mt-4 text-lg font-semibold text-navy-900">This screen is under construction</h2>
        <p className="mx-auto mt-1 max-w-md text-sm text-slate-500">This section is not available yet.</p>
        <div className="mx-auto mt-8 grid max-w-3xl gap-3 sm:grid-cols-3">
          {[0, 1, 2].map((i) => (
            <div key={i} className="space-y-2 rounded-xl border border-dashed border-slate-200 p-4">
              <div className="h-3 w-1/2 rounded bg-slate-100" /><div className="h-6 w-2/3 rounded bg-slate-100" /><div className="h-2 w-full rounded bg-slate-100" />
            </div>
          ))}
          <div className="sm:col-span-3 h-40 rounded-xl border border-dashed border-slate-200 bg-slate-50/60" />
        </div>
      </div>
    </div>
  )
}
