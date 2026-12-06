import {
  Home, LayoutDashboard, Map, ListChecks, Flame, Copy, ListOrdered, BellRing, BarChart3,
  Repeat, TrendingUp, Calculator, Network, Scale, Briefcase, ShieldCheck, Users, Tags,
  SlidersHorizontal, Upload, ScrollText, FilePlus2, FileSearch, ClipboardList, FileText, Send, FileLock2,
  User, Building2, HardHat, BadgeCheck, Landmark, Settings, Database,
} from 'lucide-react'
import { isProduction } from '../services/api'

// Every screen in the app. `phase` = the build phase that turns the placeholder into a real page.
export const PAGES = {
  home:          { path: 'home',          label: 'Home',                 icon: Home,              phase: 1, desc: 'Your starting point in CivicPulse.' },
  report:        { path: 'report',        label: 'Report Complaint',     icon: FilePlus2,         phase: 1, desc: 'Submit a civic issue with a photo and a pin on the map.' },
  myComplaints:  { path: 'my-complaints', label: 'My Complaints',        icon: ClipboardList,     phase: 1, desc: 'Follow the progress of the complaints you submitted.' },
  track:         { path: 'track',         label: 'Track Complaint',      icon: FileSearch,        phase: 1, desc: 'Look up any complaint by its ID, e.g. CP-AP-00125.' },
  dashboard:     { path: 'dashboard',     label: 'Dashboard',            icon: LayoutDashboard,   phase: 1, desc: 'City-wide KPIs, ward risk, forecasts and recommended actions.' },
  map:           { path: 'map',           label: 'Complaint Map',        icon: Map,               phase: 1, desc: 'Every complaint on an interactive map with ward boundaries and heat layers.' },
  complaints:    { path: 'complaints',    label: 'Complaints',           icon: ListChecks,        phase: 1, desc: 'Search, filter and manage all complaints.' },
  hotspots:      { path: 'hotspots',      label: 'Hotspots',             icon: Flame,             phase: 1, desc: 'DBSCAN clusters of complaints compared with a simple grid baseline.' },
  duplicates:    { path: 'duplicates',    label: 'Duplicate Review',     icon: Copy,              phase: 1, desc: 'Confirm or reject reports that look like the same problem.' },
  priority:      { path: 'priority',      label: 'Priority Queue',       icon: ListOrdered,       phase: 1, desc: 'Explainable ranking with adjustable weights.' },
  alerts:        { path: 'alerts',        label: 'Alerts',               icon: BellRing,          phase: 1, desc: 'Overdue cases and urgent public-safety hazards.' },
  analytics:     { path: 'analytics',     label: 'Wards & Departments',  icon: BarChart3,         phase: 1, desc: 'Backlog, resolution time and overdue rates by ward and department.' },
  recurrence:    { path: 'recurrence',    label: 'Repeat Complaints',    icon: Repeat,            phase: 1, desc: 'Issues reported again after being marked resolved.' },
  predictions:   { path: 'predictions',   label: 'Predictions',          icon: TrendingUp,        phase: 1, desc: '7, 14 and 30-day ward risk forecasts compared with baselines.' },
  simulator:     { path: 'simulator',     label: 'Resource Simulator',   icon: Calculator,        phase: 1, desc: 'Compare crew allocation policies under the same assumptions.' },
  relationships: { path: 'relationships', label: 'Issue Relationships',  icon: Network,           phase: 1, desc: 'Candidate links between issue categories across time and place.' },
  equity:        { path: 'equity',        label: 'Service Fairness',     icon: Scale,             phase: 1, desc: 'Per-capita rates, Gini coefficient and possible blind spots.' },
  jobs:          { path: 'jobs',          label: 'My Jobs',              icon: Briefcase,         phase: 1, desc: 'Assigned field jobs with before/after evidence upload.' },
  verification:  { path: 'verification',  label: 'Verification Queue',   icon: ShieldCheck,       phase: 1, desc: 'Review repair evidence and approve, request more, or reopen.' },
  users:         { path: 'users',         label: 'Users & Roles',        icon: Users,             phase: 1, desc: 'Manage staff accounts, roles and ward assignments.' },
  categories:    { path: 'categories',    label: 'Categories & SLAs',    icon: Tags,              phase: 1, desc: 'Issue categories, severity, deadlines and safety flags.' },
  weights:       { path: 'weights',       label: 'Weights & Thresholds', icon: SlidersHorizontal, phase: 1, desc: 'Priority weights, clustering radius, duplicate and recurrence windows.' },
  dataImport:    { path: 'data-import',   label: 'Data Import',          icon: Upload,            phase: 1, desc: 'Upload complaint CSVs and review the data-quality report.' },
  dataset:       { path: 'dataset',       label: 'Dataset',              icon: Database,          phase: 1, desc: 'Sources, generation method, quality checks, data dictionary and CSV downloads.' },
  reports:       { path: 'reports',       label: 'SLA Reports',          icon: FileText,          phase: 1, desc: 'Deadline performance by department, ward and category, as Excel or PDF.' },
  outbox:        { path: 'outbox',        label: 'Message Outbox',       icon: Send,              phase: 1, desc: 'Every SMS and email with its delivery status; retry failed ones.' },
  privacyRequests: { path: 'privacy-requests', label: 'Privacy Requests', icon: FileLock2, phase: 1, desc: 'Requests from people about their personal data, answered within 90 days.' },
  audit:         { path: 'audit',         label: 'Audit Log',            icon: ScrollText,        phase: 1, desc: 'Every status change, review and configuration change.' },
}

const P = PAGES

// The Dataset page documents the synthetic research dataset: not shown on a production installation
const DATASET = isProduction ? [] : [P.dataset]

export const ROLES = {
  citizen: {
    key: 'citizen', label: 'Citizen', icon: User,
    user: { name: 'Lakshmi Prasanna', title: 'Resident, Ward 12', initials: 'LP' },
    blurb: 'Report civic issues and track their resolution.',
    menu: [{ section: 'My Space', items: [P.home, P.report, P.myComplaints, P.track] }],
  },
  officer: {
    key: 'officer', label: 'Ward Officer', icon: Building2,
    user: { name: 'K. Ravi Teja', title: 'Ward Officer, Zone 2', initials: 'RT' },
    blurb: 'Monitor complaints, hotspots, priorities and alerts.',
    menu: [
      { section: 'Overview', items: [P.home, P.dashboard, P.map] },
      { section: 'Operations', items: [P.complaints, P.priority, P.alerts, P.duplicates] },
      { section: 'Analysis', items: [P.hotspots, P.recurrence, P.analytics, P.reports, ...DATASET] },
    ],
  },
  field: {
    key: 'field', label: 'Field Staff', icon: HardHat,
    user: { name: 'B. Suresh Kumar', title: 'Field Inspector, Drainage', initials: 'SK' },
    blurb: 'See assigned jobs and upload repair evidence.',
    menu: [{ section: 'Field Work', items: [P.home, P.jobs, P.map] }],
  },
  reviewer: {
    key: 'reviewer', label: 'Reviewer', icon: BadgeCheck,
    user: { name: 'M. Anitha Devi', title: 'Supervisor, Engineering', initials: 'AD' },
    blurb: 'Verify repair evidence and review safety flags.',
    menu: [{ section: 'Review', items: [P.home, P.verification, P.alerts, P.duplicates, P.complaints, P.reports] }],
  },
  commissioner: {
    key: 'commissioner', label: 'Commissioner', icon: Landmark,
    user: { name: 'Dr. S. Venkatesh', title: 'Municipal Commissioner', initials: 'SV' },
    blurb: 'City-wide insights, forecasts and resource planning.',
    menu: [
      { section: 'Overview', items: [P.home, P.dashboard, P.map, P.analytics, P.reports] },
      { section: 'Insights', items: [P.predictions, P.recurrence, P.relationships, P.equity] },
      { section: 'Planning', items: [P.simulator, P.hotspots, ...DATASET] },
    ],
  },
  admin: {
    key: 'admin', label: 'Administrator', icon: Settings,
    user: { name: 'P. Harsha Vardhan', title: 'IT Administrator', initials: 'HV' },
    blurb: 'Configure users, categories, thresholds and data.',
    menu: [
      { section: 'Overview', items: [P.home, P.dashboard] },
      { section: 'Configuration', items: [P.users, P.categories, P.weights] },
      { section: 'Data', items: [...DATASET, P.dataImport, P.reports, P.outbox, P.privacyRequests, P.audit] },
    ],
  },
}

export const roleList = Object.values(ROLES)

export const allowedPaths = (roleKey) =>
  new Set((ROLES[roleKey]?.menu ?? []).flatMap((s) => s.items.map((i) => i.path)))
