import { Link } from 'react-router-dom'
import Logo from '../../components/ui/Logo'

export default function NotFound() {
  return (
    <div className="grid min-h-screen place-items-center px-6 text-center">
      <div>
        <div className="flex justify-center"><Logo /></div>
        <p className="mt-10 text-7xl font-bold text-navy-900">404</p>
        <p className="mt-2 text-slate-500">This page doesn't exist.</p>
        <Link to="/" className="btn-primary mt-6">Go home</Link>
      </div>
    </div>
  )
}
