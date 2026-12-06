import { useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { Marker, useMap } from 'react-leaflet'
import { ArrowLeft, ArrowRight, Camera, CheckCircle2, Crosshair, FilePlus2, ImagePlus, MapPin, PartyPopper, ShieldAlert, Trash2 } from 'lucide-react'
import PageHeader from '../../components/ui/PageHeader'
import Card from '../../components/ui/Card'
import Skeleton from '../../components/ui/Skeleton'
import CityMap, { CITY_CENTER, pinIcon } from '../../components/map/CityMap'
import { useData } from '../../hooks'
import { useAuth } from '../../context/AuthContext'
import { useToast } from '../../context/ToastContext'
import { addComplaint, getLookups, getWardsGeo, isProduction } from '../../services'
import { findWard } from '../../utils/geo'
import CategorySuggestion from '../../components/ml/CategorySuggestion'
import { fmtDateTime, fmtHours, wardLabel } from '../../utils/format'
import { useLang } from '../../i18n'

const STEPS = ['Issue type', 'Details & photo', 'Location', 'Review']

// Leaflet's default marker images don't load through bundlers, so use a simple coloured pin instead.
const pin = pinIcon('#E23744', { selected: true }) // same red pin as the other maps

function Recenter({ point }) {
  const map = useMap()
  useEffect(() => { if (point) map.setView(point, Math.max(map.getZoom(), 15)) }, [point, map])
  return null
}

// Shrinks the photo so it fits in browser storage.
function resizeImage(file, max = 800) {
  return new Promise((resolve, reject) => {
    const img = new Image()
    img.onload = () => {
      const scale = Math.min(1, max / Math.max(img.width, img.height))
      const canvas = document.createElement('canvas')
      canvas.width = Math.round(img.width * scale)
      canvas.height = Math.round(img.height * scale)
      canvas.getContext('2d').drawImage(img, 0, 0, canvas.width, canvas.height)
      resolve(canvas.toDataURL('image/jpeg', 0.72))
      URL.revokeObjectURL(img.src)
    }
    img.onerror = reject
    img.src = URL.createObjectURL(file)
  })
}

export default function ReportComplaint() {
  const { user } = useAuth()
  const { t } = useLang()
  const toast = useToast()
  const lookups = useData(getLookups)
  const geo = useData(getWardsGeo)
  const fileRef = useRef(null)

  const [step, setStep] = useState(0)
  const [form, setForm] = useState({ category: null, description: '', landmark: '', photo: null, point: null })
  const [submitting, setSubmitting] = useState(false)
  const [created, setCreated] = useState(null)

  const ward = useMemo(() => (form.point && geo.data ? findWard(geo.data, form.point) : null), [form.point, geo.data])
  const cat = form.category && lookups.data?.category[form.category]
  const valid = [!!form.category, form.description.trim().length >= 10, !!ward, true]

  const onPhoto = async (e) => {
    const file = e.target.files?.[0]
    if (!file) return
    try { setForm((f) => ({ ...f, photo: null })); const url = await resizeImage(file); setForm((f) => ({ ...f, photo: url })) }
    catch { toast(t('Could not read that image. Try a JPG or PNG.'), 'error') }
  }

  const useMyLocation = () => {
    if (!navigator.geolocation) return toast(t('Location is not available in this browser.'), 'error')
    navigator.geolocation.getCurrentPosition(
      (p) => {
        const pt = [p.coords.latitude, p.coords.longitude]
        if (geo.data && findWard(geo.data, pt)) setForm((f) => ({ ...f, point: pt }))
        else if (isProduction) toast(t('Your location is outside GVMC limits. Tap the map to show where the problem is.'), 'info')
        else { setForm((f) => ({ ...f, point: [17.7276, 83.3015] })); toast(t('Your location is outside GVMC limits, so a central Visakhapatnam location was used. Move the pin if needed.'), 'info') }
      },
      () => toast(t('Location permission denied. Tap the map instead.'), 'error'),
      { timeout: 8000 },
    )
  }

  const submit = async () => {
    setSubmitting(true)
    const c = await addComplaint({
      category: cat.id, department: cat.dept, description: form.description.trim() + (form.landmark ? ` (near ${form.landmark})` : ''),
      lat: Number(form.point[0].toFixed(6)), lng: Number(form.point[1].toFixed(6)), ward: ward.id, wardName: ward.name,
      address: `${form.landmark ? form.landmark + ', ' : ''}${ward.name}, Visakhapatnam`, citizen: user.name, photo: form.photo,
      slaHours: cat.slaHours, severity: cat.severity, safety: cat.safety,
    })
    setSubmitting(false)
    setCreated(c)
    toast(t('Complaint {id} submitted', { id: c.id }))
  }

  const reset = () => { setCreated(null); setStep(0); setForm({ category: null, description: '', landmark: '', photo: null, point: null }) }

  if (created) {
    return (
      <div className="mx-auto max-w-xl">
        <div className="card p-8 text-center">
          <div className="mx-auto grid h-16 w-16 place-items-center rounded-full bg-emerald-50 text-emerald-600"><PartyPopper className="h-8 w-8" /></div>
          <h1 className="mt-4 text-2xl font-bold text-navy-900">{t('Complaint submitted')}</h1>
          <p className="mt-2 text-slate-500">{t('Thank you. Your complaint has been sent to the {dept} department.', { dept: t(lookups.data.department[created.department].name) })}</p>
          <div className="mt-6 rounded-2xl bg-slate-50 p-5">
            <p className="text-xs text-slate-500">{t('Your complaint ID')}</p>
            <p className="mt-1 font-mono text-2xl font-bold text-navy-900">{created.id}</p>
            <p className="mt-2 text-sm text-slate-500">{t('Target resolution: within {h} (by {when})', { h: fmtHours(cat.slaHours), when: fmtDateTime(created.dueAt) })}</p>
          </div>
          <div className="mt-6 flex flex-wrap justify-center gap-3">
            <Link to={`/app/track?id=${created.id}`} className="btn-primary">{t('Track this complaint')}</Link>
            <button className="btn-outline" onClick={reset}>{t('Report another issue')}</button>
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="mx-auto max-w-4xl">
      <PageHeader title={t('Report a Civic Issue')} subtitle={t("It takes about a minute. You'll get an ID to track progress.")} icon={FilePlus2} />

      {/* Stepper */}
      <div className="mb-6 flex items-center gap-2">
        {STEPS.map((s, i) => (
          <div key={s} className="flex flex-1 items-center gap-2">
            <span className={`grid h-8 w-8 shrink-0 place-items-center rounded-full text-sm font-bold ${i < step ? 'bg-teal-500 text-white' : i === step ? 'bg-navy-900 text-white' : 'bg-slate-200 text-slate-500'}`}>{i < step ? <CheckCircle2 className="h-4 w-4" /> : i + 1}</span>
            <span className={`hidden text-sm sm:block ${i === step ? 'font-semibold text-navy-900' : 'text-slate-500'}`}>{t(s)}</span>
            {i < STEPS.length - 1 && <div className={`h-0.5 flex-1 ${i < step ? 'bg-teal-500' : 'bg-slate-200'}`} />}
          </div>
        ))}
      </div>

      {!lookups.data || !geo.data ? <Skeleton className="h-96" /> : (
        <Card>
          {step === 0 && (
            <div>
              <h2 className="font-semibold text-navy-900">{t('What kind of problem is it?')}</h2>
              <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {lookups.data.categories.map((c) => (
                  <button key={c.id} onClick={() => setForm((f) => ({ ...f, category: c.id }))} aria-pressed={form.category === c.id}
                    className={`flex items-center gap-3 rounded-2xl border p-4 text-left transition ${form.category === c.id ? 'border-teal-500 bg-teal-50 ring-2 ring-teal-500/20' : 'border-slate-200 hover:border-slate-300'}`}>
                    <img src={`/images/categories/${c.id}.svg`} alt="" className="h-12 w-16 rounded-lg object-cover" />
                    <span>
                      <span className="flex items-center gap-1.5 font-semibold text-navy-900">{t(c.name)}{c.safety && <ShieldAlert className="h-4 w-4 text-red-600" aria-label={t('Public safety')} />}</span>
                      <span className="text-xs text-slate-500">{t('Target: within {h}', { h: fmtHours(c.slaHours) })}</span>
                    </span>
                  </button>
                ))}
              </div>
              {cat?.safety && (
                <p className="mt-4 rounded-xl bg-red-50 px-4 py-3 text-sm text-red-800 ring-1 ring-red-200">
                  <ShieldAlert className="mr-1 inline h-4 w-4" />{t('This is treated as a public-safety hazard and goes to the urgent queue. If someone is in immediate danger, call 112.')}
                </p>
              )}
            </div>
          )}

          {step === 1 && (
            <div className="grid gap-6 md:grid-cols-2">
              <div className="space-y-4">
                <div>
                  <label htmlFor="rc-desc" className="text-sm font-semibold text-navy-900">{t('Describe the problem')}</label>
                  <textarea id="rc-desc" className="input mt-1.5 h-32" maxLength={400} placeholder={t('e.g. {what} near the bus stop, getting worse after rain', { what: t(cat.name) })}
                    value={form.description} onChange={(e) => setForm((f) => ({ ...f, description: e.target.value }))} />
                  <p className={`mt-1 text-xs ${form.description.trim().length < 10 ? 'text-slate-400' : 'text-emerald-600'}`}>{form.description.trim().length}/400 · {t('at least 10 characters')}</p>
                  <CategorySuggestion text={form.description} current={form.category} lookups={lookups.data} onPick={(id) => setForm((f) => ({ ...f, category: id }))} />
                </div>
                <div>
                  <label htmlFor="rc-landmark" className="text-sm font-semibold text-navy-900">{t('Nearby landmark')} <span className="font-normal text-slate-400">{t('(optional)')}</span></label>
                  <input id="rc-landmark" className="input mt-1.5" placeholder={t('e.g. opposite Ramalayam temple')} value={form.landmark} onChange={(e) => setForm((f) => ({ ...f, landmark: e.target.value }))} />
                </div>
              </div>
              <div>
                <p className="text-sm font-semibold text-navy-900">{t('Photo')} <span className="font-normal text-slate-400">{t('(optional, helps the crew)')}</span></p>
                <input ref={fileRef} type="file" accept="image/*" capture="environment" className="hidden" onChange={onPhoto} />
                {form.photo ? (
                  <div className="relative mt-1.5">
                    <img src={form.photo} alt={t('Your photo')} className="aspect-[4/3] w-full rounded-xl object-cover" />
                    <button onClick={() => setForm((f) => ({ ...f, photo: null }))} className="absolute right-2 top-2 rounded-lg bg-white/90 p-2 text-rose-600 shadow hover:bg-white" aria-label={t('Remove photo')}><Trash2 className="h-4 w-4" /></button>
                  </div>
                ) : (
                  <button onClick={() => fileRef.current?.click()} className="mt-1.5 flex aspect-[4/3] w-full flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed border-slate-300 text-slate-500 hover:border-teal-400 hover:bg-teal-50/40">
                    <ImagePlus className="h-8 w-8" /><span className="text-sm font-medium">{t('Tap to add a photo')}</span><span className="text-xs">{t('JPG or PNG')}</span>
                  </button>
                )}
              </div>
            </div>
          )}

          {step === 2 && (
            <div>
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <h2 className="font-semibold text-navy-900">{t('Where is it?')} <span className="font-normal text-slate-500">{t('Tap the map to drop a pin.')}</span></h2>
                <button className="btn-outline py-2" onClick={useMyLocation}><Crosshair className="h-4 w-4" />{t('Use my location')}</button>
              </div>
              <CityMap wardsGeo={geo.data} showHotspots={false} center={CITY_CENTER} zoom={13} onMapClick={(pt) => setForm((f) => ({ ...f, point: pt }))} height={380} selectedWard={ward?.id}>
                {form.point && <Marker position={form.point} icon={pin} />}
                <Recenter point={form.point} />
              </CityMap>
              <div className="mt-3 rounded-xl bg-slate-50 px-4 py-3 text-sm">
                {!form.point ? <span className="text-slate-500">{t('No location selected yet.')}</span>
                  : ward ? <span className="text-navy-900"><MapPin className="mr-1 inline h-4 w-4 text-teal-600" /><strong>{wardLabel(ward.number, ward.name)}</strong> · {form.point[0].toFixed(5)}, {form.point[1].toFixed(5)}</span>
                    : <span className="text-rose-600">{t('That point is outside GVMC limits. Please choose a spot inside the dashed ward boundaries.')}</span>}
              </div>
            </div>
          )}

          {step === 3 && (
            <div className="grid gap-6 md:grid-cols-[220px_1fr]">
              <img src={form.photo ?? `/images/categories/${cat.id}.svg`} alt="" className="aspect-[4/3] w-full rounded-xl object-cover" />
              <dl className="space-y-3 text-sm">
                <div><dt className="text-xs text-slate-500">{t('Issue type')}</dt><dd className="font-semibold text-navy-900">{t(cat.name)}</dd></div>
                <div><dt className="text-xs text-slate-500">{t('Description')}</dt><dd>{form.description}{form.landmark && ` (${t('near')} ${form.landmark})`}</dd></div>
                <div><dt className="text-xs text-slate-500">{t('Location')}</dt><dd>{wardLabel(ward.number, ward.name)}</dd></div>
                <div><dt className="text-xs text-slate-500">{t('Goes to')}</dt><dd>{t(lookups.data.department[cat.dept].name)} · {t('target')} {fmtHours(cat.slaHours)}</dd></div>
                <div><dt className="text-xs text-slate-500">{t('Reported by')}</dt><dd>{user.name}</dd></div>
                {!form.photo && <p className="flex items-center gap-1.5 text-xs text-amber-700"><Camera className="h-3.5 w-3.5" />{t('No photo added. The illustration above is a placeholder.')}</p>}
              </dl>
            </div>
          )}

          <div className="mt-8 flex justify-between border-t border-slate-100 pt-5">
            <button className="btn-ghost" onClick={() => setStep((s) => s - 1)} disabled={step === 0}><ArrowLeft className="h-4 w-4" />{t('Back')}</button>
            {step < 3
              ? <button className="btn-primary" onClick={() => setStep((s) => s + 1)} disabled={!valid[step]}>{t('Continue')}<ArrowRight className="h-4 w-4" /></button>
              : <button className="btn-teal" onClick={submit} disabled={submitting}>{t(submitting ? 'Submitting…' : 'Submit complaint')}<CheckCircle2 className="h-4 w-4" /></button>}
          </div>
        </Card>
      )}
    </div>
  )
}
