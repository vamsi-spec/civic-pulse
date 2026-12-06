import { useEffect, useMemo, useState } from 'react'
import { Search, UserPlus, Users as UsersIcon } from 'lucide-react'
import PageHeader from '../../components/ui/PageHeader'
import Badge from '../../components/ui/Badge'
import Skeleton from '../../components/ui/Skeleton'
import Modal from '../../components/ui/Modal'
import { useData } from '../../hooks'
import { useAuth } from '../../context/AuthContext'
import { useToast } from '../../context/ToastContext'
import { downloadAccessReview, getLookups, getUsers, logAudit, reassignJobs, resetStaffMfa, saveUsers, sendSetupLink, signOutStaff, isLive } from '../../services'
import { timeAgo } from '../../utils/format'
import ApprovalsPanel from '../../components/auth/ApprovalsPanel'

const ROLE_LABEL = { officer: 'Ward Officer', field: 'Field Staff', reviewer: 'Reviewer', commissioner: 'Commissioner', admin: 'Administrator' }
const ROLE_TONE = { officer: 'teal', field: 'open', reviewer: 'progress', commissioner: 'medium', admin: 'neutral' }
const BLANK = { name: '', email: '', phone: '', role: 'field', department: 'roads', wards: '' }

export default function Users() {
  const { user, role } = useAuth()
  const toast = useToast()
  const [version, setVersion] = useState(0)
  const users = useData(getUsers, [version])
  const lookups = useData(getLookups)
  const [q, setQ] = useState('')
  const [filter, setFilter] = useState('all')
  const [edit, setEdit] = useState(null)

  const list = useMemo(() => (users.data ?? []).filter((u) => (filter === 'all' || u.role === filter) && `${u.name} ${u.email}`.toLowerCase().includes(q.toLowerCase())), [users.data, q, filter])

  const [issued, setIssued] = useState([]) // account setup links for new staff (production), shown once
  const [moving, setMoving] = useState(null) // field worker whose open jobs are being moved
  const [moveTo, setMoveTo] = useState('')
  const persist = async (next, msg, details) => {
    let created
    try { created = await saveUsers(next) } catch { setVersion((v) => v + 1); return }
    if (created?.length) setIssued(created)
    logAudit({ actor: user.name, role: role.key, action: 'User updated', entity: 'User', details })
    toast(msg)
    setVersion((v) => v + 1)
  }
  const toggle = (u) => persist(users.data.map((x) => (x.id === u.id ? { ...x, active: !x.active } : x)), `${u.name} ${u.active ? 'deactivated' : 'activated'}`, `${u.name} ${u.active ? 'deactivated' : 'activated'}`)
  const save = () => {
    const wards = String(edit.wards).split(',').map((x) => Number(x.trim())).filter(Boolean)
    const rec = { ...edit, wards, department: ['field', 'reviewer'].includes(edit.role) ? edit.department : null }
    if (edit.id) persist(users.data.map((x) => (x.id === edit.id ? { ...x, ...rec } : x)), `${edit.name} updated`, `Updated account of ${edit.name}`)
    else persist([{ ...rec, id: `U${String(users.data.length + 1).padStart(3, '0')}`, active: true, lastLogin: null }, ...users.data], `${edit.name} added as ${ROLE_LABEL[edit.role]}`, `Created ${ROLE_LABEL[edit.role]} account for ${edit.name}`)
    setEdit(null)
  }

  useEffect(() => {
    const onPending = (e) => toast(e.detail || 'A second administrator must approve this.')
    window.addEventListener('civicpulse:pending-approval', onPending)
    return () => window.removeEventListener('civicpulse:pending-approval', onPending)
  }, [toast])

  const act = async (fn, onOk) => {
    try { onOk(await fn()); setVersion((v) => v + 1) } catch (err) { toast(err.message, 'error') }
  }

  if (!users.data || !lookups.data) return <Skeleton className="h-[600px]" />

  return (
    <div className="space-y-6">
      {issued.length > 0 && (
        <div role="alert" className="rounded-xl border border-amber-300 bg-amber-50 px-5 py-4 text-sm text-amber-900">
          <p className="font-semibold">Account setup link{issued.length > 1 ? 's' : ''}: shown only now</p>
          <p className="mt-0.5 text-amber-800">It was also emailed. If the email may not arrive, send the link to the person privately (valid for 72 hours, works once).</p>
          <ul className="mt-2 space-y-2">
            {issued.map((u) => (
              <li key={u.email}>
                <span>{u.name} ({u.email})</span>
                <span className="mt-1 flex flex-wrap items-center gap-2">
                  <code className="max-w-full break-all rounded bg-white px-2 py-0.5 font-mono text-xs ring-1 ring-amber-200">{u.link}</code>
                  <button type="button" className="text-xs font-semibold text-amber-800 underline" onClick={() => navigator.clipboard?.writeText(u.link)}>Copy</button>
                </span>
              </li>
            ))}
          </ul>
          <button type="button" className="btn-outline mt-3 py-1.5 text-xs" onClick={() => setIssued([])}>I have noted it, hide</button>
        </div>
      )}
      {isLive && <ApprovalsPanel version={version} onDecided={() => setVersion((v) => v + 1)} />}
      <PageHeader title="Users & Roles" subtitle="Staff accounts, roles and ward or department assignments" icon={UsersIcon} actions={<>{isLive && <button className="btn-outline py-2" title="Every staff account with role, last sign-in and second step, for department heads to sign each month" onClick={() => downloadAccessReview().catch((err) => toast(err.message, 'error'))}>Access review</button>}<button className="btn-primary py-2" onClick={() => setEdit(BLANK)}><UserPlus className="h-4 w-4" />Add user</button></>} />

      <div className="card">
        <div className="flex flex-wrap gap-2 border-b border-slate-100 p-3">
          <label className="relative min-w-[220px] flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input className="input pl-9" placeholder="Search name or email" value={q} onChange={(e) => setQ(e.target.value)} />
          </label>
          <select className="input w-auto" aria-label="Filter by role" value={filter} onChange={(e) => setFilter(e.target.value)}>
            <option value="all">All roles ({users.data.length})</option>
            {Object.entries(ROLE_LABEL).map(([k, l]) => <option key={k} value={k}>{l} ({users.data.filter((u) => u.role === k).length})</option>)}
          </select>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-left text-xs text-slate-500"><tr><th className="py-3 pl-5">Name</th><th className="px-3">Role</th><th className="px-3">Assignment</th><th className="px-3">Last login</th><th className="px-3">Status</th><th className="px-3 pr-5 text-right">Actions</th></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {list.map((u) => (
                <tr key={u.id} className={u.active ? '' : 'opacity-60'}>
                  <td className="py-3 pl-5">
                    <div className="flex items-center gap-3">
                      <span className="grid h-9 w-9 place-items-center rounded-full bg-navy-900 text-xs font-bold text-white">{u.name.split(' ').filter((p) => !p.endsWith('.')).map((p) => p[0]).slice(0, 2).join('')}</span>
                      <div><p className="font-medium text-navy-900">{u.name}</p><p className="text-xs text-slate-500">{u.email}</p></div>
                    </div>
                  </td>
                  <td className="px-3"><Badge tone={ROLE_TONE[u.role]}>{ROLE_LABEL[u.role]}</Badge></td>
                  <td className="px-3 text-xs text-slate-600">{u.department ? lookups.data.department[u.department]?.name : u.wards?.length ? `Wards ${u.wards.join(', ')}` : 'City-wide'}</td>
                  <td className="px-3 text-xs text-slate-500">{u.lastLogin ? timeAgo(u.lastLogin) : 'Never'}</td>
                  <td className="px-3"><Badge tone={u.active ? 'resolved' : 'neutral'}>{u.active ? 'Active' : 'Inactive'}</Badge></td>
                  <td className="px-3 pr-5 text-right">
                    <button className="btn-ghost px-2 py-1 text-xs" onClick={() => setEdit({ ...u, wards: (u.wards ?? []).join(', ') })}>Edit</button>
                    <button className="btn-ghost px-2 py-1 text-xs" onClick={() => toggle(u)}>{u.active ? 'Deactivate' : 'Activate'}</button>
                    {isLive && <button className="btn-ghost px-2 py-1 text-xs" title="Email a new link to choose a password" onClick={() => act(() => sendSetupLink(u.id), (r) => setIssued([{ name: u.name, email: r.email, link: r.setupLink }]))}>Setup link</button>}
                    {isLive && <button className="btn-ghost px-2 py-1 text-xs" title="For a lost phone: passkeys, authenticator app and recovery codes are removed; the person sets one up again" onClick={() => act(() => resetStaffMfa(u.id), (r) => { if (!r?.pendingApproval) toast(`Second sign-in step reset for ${u.name}`) })}>Reset 2-step</button>}
                    {isLive && u.id !== user?.staff_code && <button className="btn-ghost px-2 py-1 text-xs" title="End every session of this person (lost device, leaving)" onClick={() => act(() => signOutStaff(u.id), () => toast(`${u.name} was signed out everywhere`))}>Sign out</button>}
                    {isLive && u.role === 'field' && <button className="btn-ghost px-2 py-1 text-xs" onClick={() => { setMoving(u); setMoveTo('') }}>Move jobs</button>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <Modal open={!!moving} title={moving ? `Move open jobs of ${moving.name}` : ''} onClose={() => setMoving(null)}
        footer={<><button className="btn-ghost" onClick={() => setMoving(null)}>Cancel</button><button className="btn-primary" disabled={!moveTo}
          onClick={() => act(() => reassignJobs(moving.id, moveTo), (r) => { toast(`${r.moved.length} open jobs moved to ${r.to.name}`); setMoving(null) })}>Move jobs</button></>}>
        {moving && (
          <Field label="To a field worker of the same department">
            <select className="input" value={moveTo} onChange={(e) => setMoveTo(e.target.value)}>
              <option value="">Choose…</option>
              {users.data.filter((x) => x.role === 'field' && x.active && x.department === moving.department && x.id !== moving.id)
                .map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
            </select>
          </Field>
        )}
      </Modal>

      <Modal open={!!edit} title={edit?.id ? `Edit ${edit.name}` : 'Add user'} onClose={() => setEdit(null)}
        footer={<><button className="btn-ghost" onClick={() => setEdit(null)}>Cancel</button><button className="btn-primary" disabled={!edit?.name || !edit?.email} onClick={save}>Save</button></>}>
        {edit && (
          <div className="space-y-3">
            <Field label="Full name"><input className="input" value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} /></Field>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Email"><input className="input" value={edit.email} onChange={(e) => setEdit({ ...edit, email: e.target.value })} /></Field>
              <Field label="Phone"><input className="input" value={edit.phone} onChange={(e) => setEdit({ ...edit, phone: e.target.value })} /></Field>
            </div>
            <Field label="Role">
              <select className="input" value={edit.role} onChange={(e) => setEdit({ ...edit, role: e.target.value })}>{Object.entries(ROLE_LABEL).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
            </Field>
            {['field', 'reviewer'].includes(edit.role) && (
              <Field label="Department"><select className="input" value={edit.department ?? 'roads'} onChange={(e) => setEdit({ ...edit, department: e.target.value })}>{lookups.data.departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</select></Field>
            )}
            {edit.role === 'officer' && <Field label="Wards (comma separated)"><input className="input" placeholder="11, 12, 13" value={edit.wards} onChange={(e) => setEdit({ ...edit, wards: e.target.value })} /></Field>}
            {!isLive && <p className="text-xs text-slate-400">Saved in this browser only.</p>}
          </div>
        )}
      </Modal>
    </div>
  )
}

const Field = ({ label, children }) => <label className="block"><span className="mb-1 block text-xs font-semibold text-slate-500">{label}</span>{children}</label>
