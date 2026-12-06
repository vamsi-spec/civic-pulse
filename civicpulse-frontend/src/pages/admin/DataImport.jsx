import { useMemo, useRef, useState } from 'react'
import { CheckCircle2, Download, FileSpreadsheet, TriangleAlert, Upload, XCircle } from 'lucide-react'
import PageHeader from '../../components/ui/PageHeader'
import Card from '../../components/ui/Card'
import Badge from '../../components/ui/Badge'
import { useData } from '../../hooks'
import { useAuth } from '../../context/AuthContext'
import { useToast } from '../../context/ToastContext'
import { getCategories, getComplaintIndex, getImports, getWardsGeo, importCsv, isLive, logAudit, demoNow } from '../../services'
import { parseCsv } from '../../utils/csv'
import { findWard } from '../../utils/geo'
import { fmtDateTime, wardLabel } from '../../utils/format'

const REQUIRED = ['complaint_id', 'category', 'description', 'latitude', 'longitude', 'reported_at']
const ALIASES = {
  pothole: ['pothole', 'pot hole', 'potholes'], road_damage: ['road damage', 'damaged road', 'road broken'],
  drain_blockage: ['drain blockage', 'drainage', 'drain', 'blocked drain'], waterlogging: ['waterlogging', 'water logging', 'flooding', 'flood'],
  water_leakage: ['water leakage', 'pipe leak', 'leakage', 'leak'], no_water: ['no water supply', 'no water', 'water supply'],
  streetlight: ['streetlight failure', 'streetlight', 'street light'], garbage: ['garbage not collected', 'garbage', 'waste', 'solid waste'],
  open_manhole: ['open manhole', 'manhole'], exposed_wire: ['exposed electrical wire', 'exposed wire', 'live wire', 'electric wire'],
}
const mapCategory = (v) => {
  const s = v.toLowerCase().trim().replace(/_/g, ' ')
  if (ALIASES[v]) return { id: v, fuzzy: false }
  for (const [id, words] of Object.entries(ALIASES)) if (words.includes(s)) return { id, fuzzy: false }
  for (const [id, words] of Object.entries(ALIASES)) if (words.some((w) => s.includes(w))) return { id, fuzzy: true }
  return null
}

const SAMPLE = `complaint_id,category,description,latitude,longitude,reported_at,source
GV-2611-001,Pothole,Big pothole near RTC complex,17.7310,83.3010,2026-11-01 09:15,Call Centre
GV-2611-002,drain blockage,Drain overflowing behind market,17.7425,83.2850,2026-11-01 10:40,Ward Secretariat
GV-2611-003,Street Light,Lights off on 3rd lane,17.7602,83.2511,2026-11-02 19:05,Mobile App
GV-2611-004,Water logging,Road flooded after rain,17.7208,83.3122,2026-11-02 07:30,Call Centre
GV-2611-005,Garbage dump,Bin not cleared for 3 days,17.7155,83.2954,2026-11-03 08:00,Web Portal
GV-2611-006,Mosquito menace,Mosquitoes near pond,17.7488,83.2712,2026-11-03 18:20,Call Centre
GV-2611-007,Pipe leak,Water pipe burst on main road,,83.2801,2026-11-04 06:45,Call Centre
GV-2611-008,Open manhole,Manhole cover missing near school,17.7366,83.2633,04/11/2026,Mobile App
GV-2611-009,Pothole,Pothole at junction,17.6600,83.3600,2026-11-04 11:10,Web Portal
GV-2611-003,Street Light,Lights off on 3rd lane (repeat call),17.7602,83.2511,2026-11-04 20:00,Call Centre
GV-2611-010,Exposed electrical wire,"Wire hanging low, sparks seen",17.7781,83.2402,2026-11-05 21:30,Call Centre
GV-2611-011,Road damage,Road edge washed away,17.7090,83.2899,2026-11-05 09:00,Ward Secretariat
`

function validate(rows, columns, geo, existingIds) {
  const missingCols = REQUIRED.filter((c) => !columns.includes(c))
  const seen = new Set()
  return {
    missingCols,
    rows: rows.map((r, i) => {
      const issues = [], warnings = []
      const cat = r.category ? mapCategory(r.category) : null
      if (!r.category) issues.push('Missing category')
      else if (!cat) issues.push(`Unknown category "${r.category}"`)
      else if (cat.fuzzy) warnings.push(`Category guessed as ${cat.id}`)
      if (!r.description) issues.push('Missing description')
      const lat = parseFloat(r.latitude), lng = parseFloat(r.longitude)
      let ward = null
      if (Number.isNaN(lat) || Number.isNaN(lng)) issues.push('Missing coordinates')
      else { ward = findWard(geo, [lat, lng]); if (!ward) issues.push('Outside city wards') }
      const t = /^\d{4}-\d{2}-\d{2}/.test(r.reported_at) ? new Date(r.reported_at.replace(' ', 'T')) : null
      if (!t || Number.isNaN(t.getTime())) issues.push(`Invalid date "${r.reported_at}" (use YYYY-MM-DD HH:MM)`)
      if (r.complaint_id && (seen.has(r.complaint_id) || existingIds.has(r.complaint_id))) issues.push('Duplicate complaint ID')
      seen.add(r.complaint_id)
      return { line: i + 2, ...r, categoryId: cat?.id, ward, issues, warnings, ok: issues.length === 0 }
    }),
  }
}

export default function DataImport() {
  const { user, role } = useAuth()
  const toast = useToast()
  const fileRef = useRef(null)
  const geo = useData(getWardsGeo)
  const cats = useData(getCategories)
  const index = useData(getComplaintIndex)
  const history = useData(getImports)
  const [file, setFile] = useState(null)
  const [parsed, setParsed] = useState(null)
  const [drag, setDrag] = useState(false)
  const [done, setDone] = useState([])

  const report = useMemo(() => (parsed && geo.data && index.data ? validate(parsed.rows, parsed.columns, geo.data, new Set(Object.keys(index.data))) : null), [parsed, geo.data, index.data])
  const counts = useMemo(() => {
    if (!report) return null
    const c = {}
    for (const r of report.rows) for (const i of r.issues) { const k = i.split(' "')[0].split(' (')[0]; c[k] = (c[k] ?? 0) + 1 }
    return { total: report.rows.length, valid: report.rows.filter((r) => r.ok).length, warnings: report.rows.filter((r) => r.warnings.length).length, issues: c }
  }, [report])

  const read = (f) => {
    if (!f) return
    if (!/\.csv$/i.test(f.name)) return toast('Please choose a .csv file', 'error')
    const reader = new FileReader()
    reader.onload = () => { setFile({ name: f.name, size: f.size, text: String(reader.result) }); setParsed(parseCsv(String(reader.result))) }
    reader.readAsText(f)
  }
  const loadSample = () => { setFile({ name: 'sample_complaints.csv', size: SAMPLE.length, text: SAMPLE }); setParsed(parseCsv(SAMPLE)) }
  const downloadSample = () => {
    const url = URL.createObjectURL(new Blob([SAMPLE], { type: 'text/csv' }))
    const a = document.createElement('a'); a.href = url; a.download = 'civicpulse_import_template.csv'; a.click(); URL.revokeObjectURL(url)
  }
  const [busy, setBusy] = useState(false)
  const commit = async () => {
    if (isLive) {
      setBusy(true)
      try {
        const res = await importCsv(file.name, file.text)
        toast(`${res.created.length} complaints created (${res.batch.id}) · ${res.batch.rows - res.batch.valid} rows kept aside for correction`)
        setDone((d) => [res.batch, ...d]); setParsed(null); setFile(null)
      } catch (err) {
        toast(err.message, 'error')
      } finally { setBusy(false) }
      return
    }
    const entry = { id: `IB-N${done.length + 1}`, file: file.name, uploadedBy: user.name, at: demoNow().toISOString(), rows: counts.total, valid: counts.valid }
    setDone((d) => [entry, ...d])
    logAudit({ actor: user.name, role: role.key, action: 'CSV imported', details: `Imported ${counts.valid} of ${counts.total} rows from ${file.name} (${counts.total - counts.valid} flagged, not dropped)` })
    toast(`${counts.valid} valid rows imported · ${counts.total - counts.valid} rows kept aside for correction`)
    setParsed(null); setFile(null)
  }

  const allHistory = [...done, ...(history.data ?? [])]

  return (
    <div className="space-y-6">
      <PageHeader title="Data Import" subtitle="Upload complaint records from other systems. Every row is checked, and rows with problems are kept aside, never dropped." icon={Upload} actions={<><button className="btn-outline py-2" onClick={downloadSample}><Download className="h-4 w-4" />CSV template</button></>} />

      {!parsed ? (
        <div
          onDragOver={(e) => { e.preventDefault(); setDrag(true) }}
          onDragLeave={() => setDrag(false)}
          onDrop={(e) => { e.preventDefault(); setDrag(false); read(e.dataTransfer.files?.[0]) }}
          className={`card flex flex-col items-center justify-center gap-3 border-2 border-dashed p-12 text-center transition ${drag ? 'border-teal-500 bg-teal-50' : 'border-slate-300'}`}
        >
          <div className="grid h-14 w-14 place-items-center rounded-2xl bg-teal-50 text-teal-700"><FileSpreadsheet className="h-7 w-7" /></div>
          <p className="font-semibold text-navy-900">Drag a CSV file here</p>
          <p className="text-sm text-slate-500">Required columns: {REQUIRED.join(', ')}</p>
          <input ref={fileRef} type="file" accept=".csv" className="hidden" onChange={(e) => read(e.target.files?.[0])} />
          <div className="mt-2 flex gap-2">
            <button className="btn-primary" onClick={() => fileRef.current?.click()}><Upload className="h-4 w-4" />Choose file</button>
            <button className="btn-outline" onClick={loadSample}>Try the sample file</button>
          </div>
        </div>
      ) : report && (
        <>
          <Card title={`Data-quality report for ${file.name}`} subtitle={`${counts.total} rows, ${(file.size / 1024).toFixed(1)} KB`}
            action={<div className="flex gap-2"><button className="btn-ghost py-2" onClick={() => { setParsed(null); setFile(null) }}>Cancel</button><button className="btn-teal py-2" disabled={busy || !counts.valid || report.missingCols.length > 0} onClick={commit}><CheckCircle2 className="h-4 w-4" />Import {counts.valid} valid rows</button></div>}>
            {report.missingCols.length > 0 && <p className="mb-4 rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-800">Missing required columns: <strong>{report.missingCols.join(', ')}</strong>. Download the template to see the expected format.</p>}
            <div className="grid gap-4 sm:grid-cols-4">
              <Stat label="Rows" value={counts.total} />
              <Stat label="Valid" value={counts.valid} tone="text-emerald-600" sub={`${Math.round((counts.valid / (counts.total || 1)) * 100)}%`} />
              <Stat label="Need correction" value={counts.total - counts.valid} tone="text-rose-600" />
              <Stat label="Warnings" value={counts.warnings} tone="text-amber-600" sub="imported, but check" />
            </div>
            {Object.keys(counts.issues).length > 0 && (
              <div className="mt-4 flex flex-wrap gap-2">
                {Object.entries(counts.issues).map(([k, n]) => <Badge key={k} tone="overdue">{k}: {n}</Badge>)}
              </div>
            )}
          </Card>
          <Card title="Row-by-row check" bodyClass="p-0">
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-slate-50 text-left text-xs text-slate-500"><tr><th className="py-2.5 pl-5">Line</th><th className="px-3">ID</th><th className="px-3">Category</th><th className="px-3">Description</th><th className="px-3">Ward</th><th className="px-3">Reported</th><th className="px-3 pr-5">Result</th></tr></thead>
                <tbody className="divide-y divide-slate-100">
                  {report.rows.map((r) => (
                    <tr key={r.line} className={r.ok ? '' : 'bg-rose-50/40'}>
                      <td className="py-2.5 pl-5 text-slate-400">{r.line}</td>
                      <td className="px-3 font-mono text-xs">{r.complaint_id}</td>
                      <td className="px-3">{r.category}{r.categoryId && <span className="block text-[10px] text-slate-400">→ {cats.data?.find((c) => c.id === r.categoryId)?.name}</span>}</td>
                      <td className="max-w-[220px] truncate px-3 text-slate-600">{r.description}</td>
                      <td className="px-3 text-xs">{r.ward ? wardLabel(r.ward.number, r.ward.name) : '—'}</td>
                      <td className="px-3 text-xs">{r.reported_at || '—'}</td>
                      <td className="px-3 py-2.5 pr-5 text-xs">
                        {r.ok ? <span className="flex items-center gap-1 text-emerald-700"><CheckCircle2 className="h-3.5 w-3.5" />OK{r.warnings.length > 0 && <span className="text-amber-700"> · {r.warnings[0]}</span>}</span>
                          : r.issues.map((i) => <span key={i} className="flex items-center gap-1 text-rose-700"><XCircle className="h-3.5 w-3.5 shrink-0" />{i}</span>)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </>
      )}

      <Card title="Import history" bodyClass="p-0">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-left text-xs text-slate-500"><tr><th className="py-2.5 pl-5">Batch</th><th className="px-3">File</th><th className="px-3">By</th><th className="px-3">When</th><th className="px-3 text-right">Rows</th><th className="px-3 pr-5 text-right">Valid</th></tr></thead>
          <tbody className="divide-y divide-slate-100">
            {allHistory.map((b) => (
              <tr key={b.id}>
                <td className="py-2.5 pl-5 font-mono text-xs">{b.id}</td>
                <td className="px-3">{b.file}</td>
                <td className="px-3 text-slate-600">{b.uploadedBy}</td>
                <td className="px-3 text-slate-600">{fmtDateTime(b.at)}</td>
                <td className="px-3 text-right tabular-nums">{b.rows}</td>
                <td className="px-3 pr-5 text-right tabular-nums">{b.valid} {b.valid < b.rows && <TriangleAlert className="ml-1 inline h-3.5 w-3.5 text-amber-500" />}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  )
}

function Stat({ label, value, tone = 'text-navy-900', sub }) {
  return <div className="rounded-xl bg-slate-50 p-4"><p className="text-xs text-slate-500">{label}</p><p className={`text-2xl font-bold ${tone}`}>{value}</p>{sub && <p className="text-[11px] text-slate-400">{sub}</p>}</div>
}
