import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, Pie, PieChart,
  ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'

const AXIS = { fontSize: 11, fill: '#64748B' }
const GRID = <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
const TIP = { contentStyle: { borderRadius: 12, border: '1px solid #E2E8F0', fontSize: 12 } }
const monthLabel = (m) => new Date(`${m}-01`).toLocaleDateString('en-IN', { month: 'short', year: '2-digit' })


// Charts are drawn as pictures, so each one has a text label for screen readers and a table of the same numbers
// one click away (WCAG 2.1 "text alternatives"; production phase P5).
function Figure({ label, columns, rows, children }) {
  const show = (c, r) => (c.format ? c.format(r[c.key]) : r[c.key] ?? '–')
  return (
    <figure>
      <div role="img" aria-label={label}>{children}</div>
      <details className="no-print mt-1 text-xs">
        <summary className="cursor-pointer select-none text-teal-700 hover:underline">Show the numbers as a table</summary>
        <div className="mt-2 max-h-64 overflow-auto">
          <table className="w-full text-left tabular-nums">
            <caption className="sr-only">{label}</caption>
            <thead><tr>{columns.map((c) => <th key={c.key} scope="col" className="border-b border-line py-1 pr-3 font-semibold text-navy-900">{c.label}</th>)}</tr></thead>
            <tbody>
              {rows.map((r, i) => (
                <tr key={i} className="border-b border-slate-100">
                  {columns.map((c, j) => (j === 0
                    ? <th key={c.key} scope="row" className="py-1 pr-3 font-normal text-slate-700">{show(c, r)}</th>
                    : <td key={c.key} className="py-1 pr-3 text-slate-700">{show(c, r)}</td>))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </figure>
  )
}

export function TrendChart({ data, height = 260 }) {
  return (
    <Figure label="Complaints received, resolved and gone overdue by month" columns={[{ key: 'month', label: 'Month', format: monthLabel }, { key: 'received', label: 'Received' }, { key: 'resolved', label: 'Resolved' }, { key: 'overdue', label: 'Went overdue' }]} rows={data}>
    <ResponsiveContainer width="100%" height={height}>
      <AreaChart data={data} margin={{ top: 10, right: 10, left: -18, bottom: 0 }}>
        <defs>
          <linearGradient id="gRec" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#1B2733" stopOpacity={0.25} /><stop offset="1" stopColor="#1B2733" stopOpacity={0} /></linearGradient>
          <linearGradient id="gRes" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#2F6DB5" stopOpacity={0.3} /><stop offset="1" stopColor="#2F6DB5" stopOpacity={0} /></linearGradient>
        </defs>
        {GRID}
        <XAxis dataKey="month" tickFormatter={monthLabel} tick={AXIS} tickLine={false} axisLine={false} />
        <YAxis tick={AXIS} tickLine={false} axisLine={false} />
        <Tooltip {...TIP} labelFormatter={monthLabel} />
        <Legend iconType="circle" wrapperStyle={{ fontSize: 12 }} />
        <Area type="monotone" dataKey="received" name="Received" stroke="#1B2733" strokeWidth={2} fill="url(#gRec)" />
        <Area type="monotone" dataKey="resolved" name="Resolved" stroke="#2F6DB5" strokeWidth={2} fill="url(#gRes)" />
        <Area type="monotone" dataKey="overdue" name="Went overdue" stroke="#F43F5E" strokeWidth={1.5} strokeDasharray="4 3" fill="none" />
      </AreaChart>
    </ResponsiveContainer>
    </Figure>
  )
}

export function DonutChart({ data, height = 220, valueKey = 'count', label = 'Share of complaints' }) {
  const total = data.reduce((s, d) => s + d[valueKey], 0)
  return (
    <Figure label={label} columns={[{ key: 'name', label: 'Name' }, { key: valueKey, label: 'Complaints' }]} rows={data}>
    <div className="relative">
      <ResponsiveContainer width="100%" height={height}>
        <PieChart>
          <Pie data={data} dataKey={valueKey} nameKey="name" innerRadius="62%" outerRadius="90%" paddingAngle={2} stroke="none">
            {data.map((d) => <Cell key={d.id ?? d.name} fill={d.color} />)}
          </Pie>
          <Tooltip {...TIP} />
        </PieChart>
      </ResponsiveContainer>
      <div className="pointer-events-none absolute inset-0 grid place-items-center text-center">
        <div><p className="text-2xl font-bold text-navy-900">{total.toLocaleString('en-IN')}</p><p className="text-[11px] text-slate-500">complaints</p></div>
      </div>
    </div>
    </Figure>
  )
}

export function ForecastChart({ data, height = 170 }) {
  return (
    <Figure label="Weekly complaints: actual and forecast" columns={[{ key: 'week', label: 'Week' }, { key: 'actual', label: 'Actual' }, { key: 'forecast', label: 'Forecast' }]} rows={data}>
    <ResponsiveContainer width="100%" height={height}>
      <LineChart data={data} margin={{ top: 8, right: 8, left: -24, bottom: 0 }}>
        {GRID}
        <XAxis dataKey="week" tick={{ ...AXIS, fontSize: 10 }} tickLine={false} axisLine={false} interval={1} />
        <YAxis tick={AXIS} tickLine={false} axisLine={false} allowDecimals={false} />
        <Tooltip {...TIP} />
        <ReferenceLine x="W-1" stroke="#94A3B8" strokeDasharray="3 3" label={{ value: 'today', fontSize: 10, fill: '#64748B', position: 'insideTopRight' }} />
        <Line type="monotone" dataKey="actual" name="Actual" stroke="#1B2733" strokeWidth={2} dot={false} connectNulls={false} />
        <Line type="monotone" dataKey="forecast" name="Forecast" stroke="#2F6DB5" strokeWidth={2.5} strokeDasharray="5 4" dot={{ r: 3 }} connectNulls />
      </LineChart>
    </ResponsiveContainer>
    </Figure>
  )
}

export function HBarList({ items, max }) {
  const top = max ?? Math.max(...items.map((i) => i.value), 1)
  return (
    <div className="space-y-2.5">
      {items.map((i) => (
        <div key={i.label}>
          <div className="mb-1 flex justify-between text-xs"><span className="text-slate-600">{i.label}</span><span className="font-semibold text-navy-900">{i.value}</span></div>
          <div className="h-2 rounded-full bg-slate-100" aria-hidden="true"><div className="h-2 rounded-full" style={{ width: `${(i.value / top) * 100}%`, background: i.color ?? '#2F6DB5' }} /></div>
        </div>
      ))}
    </div>
  )
}

export function SimpleBar({ data, xKey, bars, height = 260, layout = 'horizontal', label = 'Bar chart', xLabel = 'Name' }) {
  const vertical = layout === 'vertical'
  return (
    <Figure label={label} columns={[{ key: xKey, label: xLabel }, ...bars.map((b) => ({ key: b.key, label: b.name }))]} rows={data}>
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} layout={layout} margin={{ top: 8, right: 10, left: vertical ? 10 : -18, bottom: 0 }}>
        {GRID}
        {vertical ? <XAxis type="number" tick={AXIS} tickLine={false} axisLine={false} /> : <XAxis dataKey={xKey} tick={AXIS} tickLine={false} axisLine={false} />}
        {vertical ? <YAxis type="category" dataKey={xKey} tick={AXIS} tickLine={false} axisLine={false} width={110} /> : <YAxis tick={AXIS} tickLine={false} axisLine={false} />}
        <Tooltip {...TIP} />
        {bars.length > 1 && <Legend iconType="circle" wrapperStyle={{ fontSize: 12 }} />}
        {bars.map((b) => <Bar key={b.key} dataKey={b.key} name={b.name} fill={b.color} radius={vertical ? [0, 4, 4, 0] : [4, 4, 0, 0]} stackId={b.stack} />)}
      </BarChart>
    </ResponsiveContainer>
    </Figure>
  )
}
