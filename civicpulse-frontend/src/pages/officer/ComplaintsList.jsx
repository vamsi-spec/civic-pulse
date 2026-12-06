import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ArrowDown, ArrowUp, ChevronLeft, ChevronRight, Download, ListChecks, Search, ShieldAlert, X } from 'lucide-react'
import PageHeader from '../../components/ui/PageHeader'
import Badge from '../../components/ui/Badge'
import Skeleton from '../../components/ui/Skeleton'
import EmptyState from '../../components/ui/EmptyState'
import { useData } from '../../hooks'
import { useFilters, DATE_RANGES } from '../../context/FilterContext'
import { downloadComplaintsCsv, getComplaintPage, getComplaints, getLookups, isLive } from '../../services'
import { fmtDateTime, priorityTone, statusTone, timeAgo } from '../../utils/format'
import { downloadCsv } from '../../utils/csv'

const PAGE = 15
const STATUS_TABS = [
  ['open', 'Open'], ['all', 'All'], ['In Progress', 'In progress'], ['Resolved', 'Awaiting review'], ['Closed', 'Closed'], ['Merged', 'Merged'],
]

export default function ComplaintsList() {
  const navigate = useNavigate()
  const { ward, days } = useFilters()
  const [f, setF] = useState({ status: 'open', category: 'all', priority: 'all', department: 'all', search: '', overdueOnly: false })
  const [sort, setSort] = useState({ key: 'priorityScore', dir: 'desc' })
  const [page, setPage] = useState(1)
  const [q, setQ] = useState('')

  useEffect(() => { const t = setTimeout(() => setF((s) => ({ ...s, search: q })), 250); return () => clearTimeout(t) }, [q])
  useEffect(() => setPage(1), [f, ward, days, sort])

  const lookups = useData(getLookups)
  const filters = { ward, days, ...f, overdue: f.overdueOnly ? true : undefined }
  // only the visible page is fetched; the server sorts and counts (phase P6)
  const { data, loading } = useData(
    () => getComplaintPage(filters, sort, page, PAGE),
    [ward, days, f.status, f.category, f.priority, f.department, f.search, f.overdueOnly, sort.key, sort.dir, page],
  )
  const total = data?.count ?? 0
  const rows = data?.rows ?? []
  const pages = Math.max(1, Math.ceil(total / PAGE))
  const visible = rows
  const set = (k) => (e) => setF((s) => ({ ...s, [k]: e.target.value }))
  const activeChips = useMemo(() => ['category', 'priority', 'department'].filter((k) => f[k] !== 'all'), [f])

  const exportCsv = async () => (isLive ? downloadComplaintsCsv(filters) : downloadCsv(`civicpulse-complaints-${new Date().toISOString().slice(0, 10)}.csv`, await getComplaints(filters, sort), [
    { label: 'ID', value: 'id' }, { label: 'Category', value: (r) => lookups.data.category[r.category].name },
    { label: 'Description', value: 'description' }, { label: 'Ward', value: (r) => `${r.ward} - ${r.wardName}` },
    { label: 'Status', value: 'status' }, { label: 'Priority', value: 'priority' }, { label: 'Score', value: 'priorityScore' },
    { label: 'Created', value: 'createdAt' }, { label: 'Due', value: 'dueAt' }, { label: 'Overdue', value: (r) => (r.overdue ? 'Yes' : 'No') },
    { label: 'Assigned to', value: 'assignedTo' }, { label: 'Latitude', value: 'lat' }, { label: 'Longitude', value: 'lng' },
    { label: 'Synthetic', value: () => 'Yes' },
  ]))

  const Th = ({ k, children, className = '' }) => (
    <th className={`px-3 py-3 ${className}`}>
      <button className="inline-flex items-center gap-1 hover:text-navy-900" onClick={() => setSort((s) => ({ key: k, dir: s.key === k && s.dir === 'desc' ? 'asc' : 'desc' }))}>
        {children}{sort.key === k && (sort.dir === 'desc' ? <ArrowDown className="h-3 w-3" /> : <ArrowUp className="h-3 w-3" />)}
      </button>
    </th>
  )

  return (
    <div>
      <PageHeader
        title="Complaints"
        subtitle={`${ward === 'all' ? 'All wards' : `Ward ${ward}`}, ${DATE_RANGES.find((r) => r.days === days)?.label.toLowerCase()}`}
        icon={ListChecks}
        actions={<><button className="btn-outline py-2" onClick={exportCsv} disabled={!rows.length || !lookups.data}><Download className="h-4 w-4" />Export CSV</button></>}
      />

      <div className="card">
        <div className="flex flex-wrap gap-1 border-b border-slate-100 px-3 pt-3">
          {STATUS_TABS.map(([v, l]) => (
            <button key={v} onClick={() => setF((s) => ({ ...s, status: v }))}
              className={`rounded-t-lg px-3.5 py-2 text-sm font-semibold ${f.status === v ? 'border-b-2 border-teal-500 text-navy-900' : 'text-slate-500 hover:text-navy-900'}`}>{l}</button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2 p-3">
          <label className="relative min-w-[220px] flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input className="input pl-9" placeholder="Search ID, description, citizen, address…" value={q} onChange={(e) => setQ(e.target.value)} />
          </label>
          <select className="input w-auto" aria-label="Category" value={f.category} onChange={set('category')}>
            <option value="all">All categories</option>
            {lookups.data?.categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
          <select className="input w-auto" aria-label="Priority" value={f.priority} onChange={set('priority')}>
            <option value="all">All priorities</option><option>High</option><option>Medium</option><option>Low</option>
          </select>
          <select className="input w-auto" aria-label="Department" value={f.department} onChange={set('department')}>
            <option value="all">All departments</option>
            {lookups.data?.departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
          </select>
          <label className="flex items-center gap-2 rounded-xl px-2 text-sm text-slate-600">
            <input type="checkbox" className="h-4 w-4 accent-teal-600" checked={f.overdueOnly} onChange={(e) => setF((s) => ({ ...s, overdueOnly: e.target.checked }))} />Overdue only
          </label>
        </div>

        {activeChips.length > 0 && lookups.data && (
          <div className="flex flex-wrap gap-2 px-3 pb-3">
            {activeChips.map((k) => (
              <button key={k} onClick={() => setF((s) => ({ ...s, [k]: 'all' }))} className="flex items-center gap-1 rounded-full bg-teal-50 px-3 py-1 text-xs font-semibold text-teal-700 ring-1 ring-teal-200">
                {k === 'category' ? lookups.data.category[f[k]].name : k === 'department' ? lookups.data.department[f[k]].name : `${f[k]} priority`}<X className="h-3 w-3" />
              </button>
            ))}
          </div>
        )}

        {loading || !lookups.data ? <div className="p-4"><Skeleton className="h-96" /></div> : rows.length === 0 ? (
          <EmptyState title="No complaints match" text="Try a different status tab, clear some filters, or widen the date range in the top bar." />
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-slate-50 text-left text-xs tracking-wide text-slate-500">
                  <tr>
                    <Th k="id" className="pl-5">ID</Th>
                    <th className="px-3 py-3">Issue</th>
                    <Th k="ward">Ward</Th>
                    <Th k="priorityScore">Priority</Th>
                    <Th k="status">Status</Th>
                    <Th k="createdAt">Reported</Th>
                    <Th k="dueAt">Due</Th>
                    <th className="px-3 py-3 pr-5">Assigned</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {visible.map((c) => {
                    const cat = lookups.data.category[c.category]
                    return (
                      <tr key={c.id} onClick={() => navigate(`/app/complaints/${c.id}`)} className="cursor-pointer hover:bg-teal-50/40">
                        <td className="whitespace-nowrap py-3 pl-5 pr-3 font-mono text-xs text-navy-900">
                          {c.id}{c.isNew && <Badge tone="teal" className="ml-1.5">New</Badge>}
                        </td>
                        <td className="max-w-[320px] px-3 py-3">
                          <div className="flex items-center gap-2">
                            <span className="h-2 w-2 shrink-0 rounded-full" style={{ background: cat.color }} />
                            <span className="font-medium text-navy-900">{cat.name}</span>
                            {c.safety && <ShieldAlert className="h-4 w-4 text-red-600" />}
                            {c.reportCount > 1 && <span className="rounded bg-violet-50 px-1.5 text-[10px] font-semibold text-violet-700">×{c.reportCount}</span>}
                          </div>
                          <p className="truncate text-xs text-slate-500">{c.description}</p>
                        </td>
                        <td className="whitespace-nowrap px-3 py-3 text-slate-600">{c.ward} · {c.wardName}</td>
                        <td className="px-3 py-3"><Badge tone={priorityTone(c.priority)}>{c.priority} · {Math.round(c.priorityScore)}</Badge></td>
                        <td className="px-3 py-3"><Badge tone={statusTone(c.status)}>{c.status}</Badge></td>
                        <td className="whitespace-nowrap px-3 py-3 text-slate-600" title={fmtDateTime(c.createdAt)}>{timeAgo(c.createdAt)}</td>
                        <td className={`whitespace-nowrap px-3 py-3 ${c.overdue && c.isOpen ? 'font-semibold text-rose-600' : 'text-slate-600'}`}>{fmtDateTime(c.dueAt)}</td>
                        <td className="whitespace-nowrap px-3 py-3 pr-5 text-slate-600">{c.assignedTo ?? <span className="text-slate-400">Unassigned</span>}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
            <div className="flex items-center justify-between border-t border-slate-100 px-5 py-3 text-sm text-slate-500">
              <span>Showing {(page - 1) * PAGE + 1}–{Math.min(page * PAGE, total)} of {total.toLocaleString('en-IN')}</span>
              <div className="flex items-center gap-1">
                <button className="btn-ghost px-2 py-1.5" disabled={page === 1} onClick={() => setPage((p) => p - 1)} aria-label="Previous page"><ChevronLeft className="h-4 w-4" /></button>
                <span className="px-2 font-medium text-navy-900">{page} / {pages}</span>
                <button className="btn-ghost px-2 py-1.5" disabled={page === pages} onClick={() => setPage((p) => p + 1)} aria-label="Next page"><ChevronRight className="h-4 w-4" /></button>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  )
}
