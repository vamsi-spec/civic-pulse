import { useEffect, useState } from 'react'
import { Sparkles, Check } from 'lucide-react'
import { classifyText } from '../../services/mlService'

// Under the description box: what the classifier thinks the complaint is about.
// Shows nothing in demo mode, for short texts, or when the server is unreachable.
export default function CategorySuggestion({ text, current, lookups, onPick }) {
  const [result, setResult] = useState(null)

  useEffect(() => {
    const t = text.trim()
    if (t.length < 15) { setResult(null); return undefined }
    let alive = true
    const timer = setTimeout(() => {
      classifyText(t).then((r) => alive && setResult(r)).catch(() => alive && setResult(null))
    }, 600) // wait until the citizen pauses typing
    return () => { alive = false; clearTimeout(timer) }
  }, [text])

  const top = result?.suggestions?.[0]
  if (!top || top.probability < 0.4 || !lookups?.category[top.category]) return null
  const pct = Math.round(top.probability * 100)

  if (top.category === current) {
    return <p className="mt-2 flex items-center gap-1.5 text-xs text-emerald-700"><Check className="h-3.5 w-3.5" />The description matches the category you chose ({pct}% sure).</p>
  }
  return (
    <div className="mt-2 flex flex-wrap items-center gap-2 rounded-lg border border-teal-200 bg-teal-50 px-3 py-2 text-sm text-navy-900">
      <Sparkles className="h-4 w-4 shrink-0 text-teal-600" />
      <span>This sounds like <strong>{lookups.category[top.category].name}</strong> ({pct}% sure).</span>
      <button type="button" className="ml-auto text-sm font-semibold text-teal-700 hover:underline" onClick={() => onPick(top.category)}>
        Use this category
      </button>
    </div>
  )
}
