import { useEffect, useRef, useState } from 'react'
import { Outlet, useLocation } from 'react-router-dom'
import { TriangleAlert, X } from 'lucide-react'
import Sidebar from './Sidebar'
import Topbar from './Topbar'
import ErrorBoundary from './ErrorBoundary'
import OfflineBanner from './OfflineBanner'
import { useLang } from '../../i18n'
import { PAGES } from '../../config/roles'

export default function AppLayout() {
  const [open, setOpen] = useState(false)
  const [loadError, setLoadError] = useState(null)
  const { pathname } = useLocation()
  const { t } = useLang()
  const mainRef = useRef(null)
  const firstLoad = useRef(true)

  // Page title + scroll to top on navigation
  useEffect(() => {
    const seg = pathname.split('/')[2]
    const page = Object.values(PAGES).find((p) => p.path === seg)
    const detail = pathname.split('/')[3]
    document.title = `${detail ? `${detail} · ` : ''}${page?.label ?? 'CivicPulse'} · CivicPulse`
    window.scrollTo({ top: 0 })
    // after moving to another page, screen-reader and keyboard users start at its content (not the menu)
    if (firstLoad.current) firstLoad.current = false
    else mainRef.current?.focus({ preventScroll: true })
  }, [pathname])

  useEffect(() => {
    const onErr = (e) => setLoadError(e.detail)
    window.addEventListener('civicpulse:error', onErr)
    return () => window.removeEventListener('civicpulse:error', onErr)
  }, [])

  return (
    <div className="min-h-screen">
      <a href="#main" className="skip-link">{t('Skip to main content')}</a>
      <Sidebar open={open} onClose={() => setOpen(false)} />
      <div className="lg:pl-64">
        <Topbar onMenu={() => setOpen(true)} />
        <OfflineBanner />
        {loadError && (
          <div role="alert" className="no-print flex items-center gap-3 bg-rose-700 px-6 py-2.5 text-sm text-white">
            <TriangleAlert className="h-4 w-4 shrink-0" /><span className="flex-1">Some data could not be loaded: {loadError}</span>
            <button onClick={() => setLoadError(null)} aria-label="Dismiss"><X className="h-4 w-4" /></button>
          </div>
        )}
        <main id="main" ref={mainRef} tabIndex={-1} className="mx-auto max-w-[1400px] px-4 py-6 md:px-6">
          <ErrorBoundary resetKey={pathname}><Outlet /></ErrorBoundary>
        </main>
      </div>
    </div>
  )
}
