import React from 'react'
import ReactDOM from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import App from './App.jsx'
import { AuthProvider } from './context/AuthContext.jsx'
import { FilterProvider } from './context/FilterContext.jsx'
import { ToastProvider } from './context/ToastContext.jsx'
import { LanguageProvider } from './i18n'
import 'leaflet/dist/leaflet.css'
import './index.css'
import { syncClock } from './services/api'
import { registerServiceWorker } from './services/pwa'

registerServiceWorker() // production builds only: installable app that opens offline
// development only: open the site with ?axe=1 to check every page with axe-core (?axe=0 switches it off)
if (import.meta.env.DEV) {
  const flag = new URLSearchParams(location.search).get('axe')
  if (flag !== null) localStorage.setItem('civicpulse.axe', flag)
  if (localStorage.getItem('civicpulse.axe') === '1') import('./dev/axe').then((m) => m.startAxe())
}

// Live/production: take the server's clock before the first screen (at most ~1 s; falls back to this device's clock)
const ready = Promise.race([syncClock(), new Promise((r) => setTimeout(r, 1200))])

ready.then(() => ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <BrowserRouter>
      <LanguageProvider>
      <AuthProvider>
        <FilterProvider>
          <ToastProvider>
            <App />
          </ToastProvider>
        </FilterProvider>
      </AuthProvider>
      </LanguageProvider>
    </BrowserRouter>
  </React.StrictMode>,
))
