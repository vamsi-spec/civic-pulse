// Mark: four wards, one flagged. Wordmark in a single colour.
export default function Logo({ light = false, size = 'md' }) {
  const box = size === 'lg' ? 34 : 28
  const text = size === 'lg' ? 'text-2xl' : 'text-lg'
  return (
    <div className="flex items-center gap-2.5">
      <svg width={box} height={box} viewBox="0 0 32 32" aria-hidden="true">
        <rect x="1" y="1" width="14" height="14" rx="2" fill={light ? '#FFFFFF' : '#1B2733'} opacity={light ? 0.35 : 0.18} />
        <rect x="17" y="1" width="14" height="14" rx="2" fill={light ? '#FFFFFF' : '#1B2733'} opacity={light ? 0.35 : 0.18} />
        <rect x="1" y="17" width="14" height="14" rx="2" fill={light ? '#FFFFFF' : '#1B2733'} opacity={light ? 0.35 : 0.18} />
        <rect x="17" y="17" width="14" height="14" rx="2" fill="#FC4E2A" />
        <circle cx="24" cy="24" r="3" fill="#FFFFFF" />
      </svg>
      <span className={`font-bold tracking-tight ${text} ${light ? 'text-white' : 'text-navy-900'}`}>CivicPulse</span>
    </div>
  )
}
