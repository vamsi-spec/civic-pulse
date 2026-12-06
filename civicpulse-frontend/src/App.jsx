import { lazy, Suspense } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import Landing from './pages/public/Landing'
import Login from './pages/public/Login'
import NotFound from './pages/public/NotFound'
import AccountLink from './pages/public/AccountLink'
import PrivacyNotice from './pages/public/PrivacyNotice'
import AppLayout from './components/layout/AppLayout'
import RoleGuard from './components/layout/RoleGuard'
import Skeleton from './components/ui/Skeleton'
import ComingSoon from './pages/common/ComingSoon'
import { PAGES } from './config/roles'

// Each page is loaded only when it is first opened, so the site starts faster.
const PAGE_COMPONENTS = {
  home: lazy(() => import('./pages/common/RoleHome')),
  dashboard: lazy(() => import('./pages/officer/Dashboard')),
  map: lazy(() => import('./pages/officer/MapView')),
  complaints: lazy(() => import('./pages/officer/ComplaintsList')),
  report: lazy(() => import('./pages/citizen/ReportComplaint')),
  myComplaints: lazy(() => import('./pages/citizen/MyComplaints')),
  track: lazy(() => import('./pages/citizen/TrackComplaint')),
  hotspots: lazy(() => import('./pages/officer/Hotspots')),
  duplicates: lazy(() => import('./pages/officer/Duplicates')),
  priority: lazy(() => import('./pages/officer/PriorityQueue')),
  alerts: lazy(() => import('./pages/officer/Alerts')),
  analytics: lazy(() => import('./pages/officer/Analytics')),
  predictions: lazy(() => import('./pages/insights/Predictions')),
  recurrence: lazy(() => import('./pages/insights/Recurrence')),
  simulator: lazy(() => import('./pages/insights/Simulator')),
  relationships: lazy(() => import('./pages/insights/Relationships')),
  equity: lazy(() => import('./pages/insights/Equity')),
  jobs: lazy(() => import('./pages/field/MyJobs')),
  verification: lazy(() => import('./pages/reviewer/VerificationQueue')),
  users: lazy(() => import('./pages/admin/Users')),
  categories: lazy(() => import('./pages/admin/Categories')),
  weights: lazy(() => import('./pages/admin/Weights')),
  dataImport: lazy(() => import('./pages/admin/DataImport')),
  audit: lazy(() => import('./pages/admin/AuditLog')),
  dataset: lazy(() => import('./pages/common/Dataset')),
  reports: lazy(() => import('./pages/officer/Reports')),
  outbox: lazy(() => import('./pages/admin/Outbox')),
  privacyRequests: lazy(() => import('./pages/admin/PrivacyRequests')),
}
const ComplaintDetail = lazy(() => import('./pages/officer/ComplaintDetail'))
const AccountSecurity = lazy(() => import('./pages/common/AccountSecurity'))

const PageLoading = () => (
  <div className="space-y-4">
    <Skeleton className="h-16 w-1/3" />
    <div className="grid gap-4 sm:grid-cols-3">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-24" />)}</div>
    <Skeleton className="h-96" />
  </div>
)

export default function App() {
  return (
    <Suspense fallback={<div className="p-6"><PageLoading /></div>}>
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/login" element={<Login />} />
        <Route path="/privacy" element={<PrivacyNotice />} />
        <Route path="/account/forgot" element={<AccountLink mode="forgot" />} />
        <Route path="/account/setup" element={<AccountLink mode="setup" />} />
        <Route path="/account/reset" element={<AccountLink mode="reset" />} />
        <Route path="/app" element={<RoleGuard><AppLayout /></RoleGuard>}>
          <Route index element={<Navigate to="home" replace />} />
          {Object.entries(PAGES).map(([key, page]) => {
            const Component = PAGE_COMPONENTS[key]
            return (
              <Route
                key={key}
                path={page.path}
                element={
                  <RoleGuard page={page.path}>
                    <Suspense fallback={<PageLoading />}>{Component ? <Component /> : <ComingSoon page={page} />}</Suspense>
                  </RoleGuard>
                }
              />
            )
          })}
          {/* Detail page: open to every staff role (links come from the map, alerts, queues…) */}
          <Route path="complaints/:id" element={<RoleGuard deny={['citizen']}><Suspense fallback={<PageLoading />}><ComplaintDetail /></Suspense></RoleGuard>} />
          <Route path="account" element={<Suspense fallback={<PageLoading />}><AccountSecurity /></Suspense>} />
          <Route path="*" element={<Navigate to="home" replace />} />
        </Route>
        <Route path="*" element={<NotFound />} />
      </Routes>
    </Suspense>
  )
}
