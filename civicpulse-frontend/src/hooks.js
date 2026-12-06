import { useEffect, useState } from 'react'

// Loads data from a service function and tracks loading / error state.
// Usage: const { data, loading, error } = useData(() => getKpis(filters), [filters.ward])
export function useData(fn, deps = []) {
  const [state, setState] = useState({ data: null, loading: true, error: null })
  useEffect(() => {
    let alive = true
    setState((s) => ({ ...s, loading: true }))
    fn()
      .then((data) => alive && setState({ data, loading: false, error: null }))
      .catch((error) => {
        if (!alive) return
        setState({ data: null, loading: false, error })
        window.dispatchEvent(new CustomEvent('civicpulse:error', { detail: error.message }))
      })
    return () => { alive = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps)
  return state
}
