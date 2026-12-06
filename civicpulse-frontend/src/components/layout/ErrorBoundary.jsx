import { Component } from 'react'
import { RefreshCw, TriangleAlert } from 'lucide-react'

// Catches rendering errors in a page so the rest of the app keeps working.
export default class ErrorBoundary extends Component {
  state = { error: null }
  static getDerivedStateFromError(error) { return { error } }
  componentDidUpdate(prev) { if (prev.resetKey !== this.props.resetKey && this.state.error) this.setState({ error: null }) }
  render() {
    if (!this.state.error) return this.props.children
    return (
      <div className="card mx-auto mt-10 max-w-lg p-8 text-center">
        <div className="mx-auto grid h-12 w-12 place-items-center rounded-2xl bg-rose-50 text-rose-600"><TriangleAlert className="h-6 w-6" /></div>
        <h2 className="mt-4 text-lg font-semibold text-navy-900">Something went wrong on this page</h2>
        <p className="mt-1 text-sm text-slate-500">{String(this.state.error.message ?? this.state.error)}</p>
        <button className="btn-primary mt-6" onClick={() => window.location.reload()}><RefreshCw className="h-4 w-4" />Reload</button>
      </div>
    )
  }
}
