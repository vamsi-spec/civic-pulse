// Attribution line under a photo (required for Creative Commons images).
export default function PhotoCredit({ credit, className = '' }) {
  if (!credit) return null
  if (credit.sourceName === 'Illustration') return <p className={`text-[10px] text-slate-400 ${className}`}>Illustration (no real photo yet)</p>
  if (credit.sourceName === 'Team photo') return <p className={`text-[10px] text-slate-400 ${className}`}>Photo: CivicPulse team</p>
  return (
    <p className={`truncate text-[10px] text-slate-400 ${className}`} title={`${credit.author} · ${credit.license}`}>
      Photo: {credit.author} ·{' '}
      {credit.licenseUrl ? <a href={credit.licenseUrl} target="_blank" rel="noreferrer" className="underline">{credit.license}</a> : credit.license}
      {credit.source && <> · <a href={credit.source} target="_blank" rel="noreferrer" className="underline">{credit.sourceName}</a></>}
    </p>
  )
}
