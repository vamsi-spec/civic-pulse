import { API_URL, apiGet, apiPut, invalidate, isLive, load, readChanges, writeChanges } from './api'

export async function getCategories() {
  const base = await load('categories.json')
  const { categories } = readChanges()
  return categories ?? base
}
export const getDepartments = () => load('departments.json')
export const getMeta = () => load('meta.json')
export async function getConfig() {
  const base = await load('config.json')
  if (isLive) return base
  const { config } = readChanges()
  return config ? { ...base, ...config } : base
}

// Live mode: saved on the server (admin only, written to the audit log). Demo mode: kept in this browser tab.
export async function saveConfig(config) {
  if (isLive) {
    try {
      await apiPut('/api/config/', config)
      invalidate('config.json')
    } catch (err) {
      window.dispatchEvent(new CustomEvent('civicpulse:error', { detail: err.message }))
      throw err
    }
    return
  }
  const ch = readChanges(); ch.config = config; writeChanges(ch)
}
// Live mode: saved on the server (admin only); severity changes re-score open complaints.
export async function saveCategories(categories) {
  if (!isLive) { const ch = readChanges(); ch.categories = categories; writeChanges(ch); return }
  try {
    await apiPut('/api/categories/', categories)
    invalidate('categories.json')
  } catch (err) {
    window.dispatchEvent(new CustomEvent('civicpulse:error', { detail: err.message }))
    throw err
  }
}

export async function getLookups() {
  const [categories, departments] = await Promise.all([getCategories(), getDepartments()])
  return {
    categories,
    departments,
    category: Object.fromEntries(categories.map((c) => [c.id, c])),
    department: Object.fromEntries(departments.map((d) => [d.id, d])),
  }
}

// Dataset manifest and data dictionary.
// Demo: files in /public/dataset (npm run export-dataset). Live: exported from the database into the server's media folder.
export const datasetUrl = (file) => (isLive ? `${API_URL}/media/dataset/${file}` : `/dataset/${file}`)
export const getDatasetManifest = () => (isLive
  ? apiGet('/api/dataset/manifest/')
  : fetch('/dataset/manifest.json').then((r) => { if (!r.ok) throw new Error('Dataset manifest missing. Run "npm run export-dataset".'); return r.json() }))
export async function getDataDictionary() {
  if (isLive) await getDatasetManifest() // makes sure the files exist
  return fetch(datasetUrl('data_dictionary.csv')).then((r) => r.text())
}
