import { Navigate, useLocation } from 'react-router-dom'
import { useAuth } from '../../context/AuthContext'
import { allowedPaths } from '../../config/roles'

// Sends signed-out users to /login and blocks pages that are not in the current role's menu.
export default function RoleGuard({ children, page, deny = [] }) {
  const { roleKey, user, isLive } = useAuth()
  const location = useLocation()
  if (!roleKey) return <Navigate to="/login" replace state={{ from: location }} />
  // Live: a new password, two-step sign-in, the privacy notice or (citizens) a name is needed before anything else
  const unfinished = isLive && user && (user.mustChangePassword || user.mfaSetupRequired || user.privacyRequired || user.profileRequired || (user.role === 'citizen' && !user.name))
  if (unfinished && location.pathname !== '/app/account') return <Navigate to="/app/account" replace />
  if (deny.includes(roleKey)) return <Navigate to="/app/home" replace />
  if (page && !allowedPaths(roleKey).has(page)) return <Navigate to="/app/home" replace />
  return children
}
