import fs from 'node:fs'
import path from 'node:path'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Production builds (npm run build:prod) must not ship the synthetic demo files: remove them from dist/.
const dropDemoData = (on) => ({
  name: 'civicpulse-drop-demo-data',
  apply: 'build',
  closeBundle() {
    if (!on) return
    for (const dir of ['data', 'dataset']) fs.rmSync(path.resolve('dist', dir), { recursive: true, force: true })
    console.log('civicpulse: production build, demo data folders left out of dist/')
  },
})

export default defineConfig(({ mode }) => ({
  plugins: [react(), dropDemoData(mode === 'prod' || process.env.VITE_APP_MODE === 'production')],
  server: { port: 5173, open: true },
  build: {
    chunkSizeWarningLimit: 900,
    rollupOptions: {
      output: {
        // keep big libraries in their own cached files
        manualChunks: { react: ['react', 'react-dom', 'react-router-dom'], maps: ['leaflet', 'react-leaflet'], charts: ['recharts'] },
      },
    },
  },
}))
