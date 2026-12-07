import { useEffect, useState } from 'react'
import { getPublicWards } from '../../services/govAuth'
import { useLang } from '../../i18n'

// The registration details a citizen gives (same form when registering and on the account page).
// Only what is needed to handle complaints: no date of birth, no ID numbers (DPDP Act: purpose limitation).
export const GENDERS = [['female', 'Female'], ['male', 'Male'], ['transgender', 'Transgender'], ['not_said', 'Prefer not to say']]
export const EMPTY_DETAILS = { name: '', gender: '', address: '', locality: '', pincode: '', ward: '', email: '', language: 'en' }

export default function CitizenDetails({ value, onChange, errors = {}, showEmail = true }) {
  const { t } = useLang()
  const [wards, setWards] = useState([])
  useEffect(() => { getPublicWards().then(setWards).catch(() => setWards([])) }, [])
  const set = (k) => (e) => onChange({ ...value, [k]: e.target.value })
  const err = (k) => errors?.[k]?.[0] && <p className="mt-1 text-xs text-rose-600" role="alert">{t(errors[k][0])}</p>
  const label = 'block text-sm font-medium text-navy-900'

  return (
    <div className="grid gap-3 sm:grid-cols-2">
      <label className={`${label} sm:col-span-2`}>{t('Full name')} <span className="text-rose-600">*</span>
        <input className="input mt-1" autoComplete="name" required maxLength={120} value={value.name} onChange={set('name')} />{err('name')}
      </label>
      <label className={label}>{t('Gender')} <span className="text-rose-600">*</span>
        <select className="input mt-1" required value={value.gender} onChange={set('gender')}>
          <option value="">{t('Choose…')}</option>
          {GENDERS.map(([v, l]) => <option key={v} value={v}>{t(l)}</option>)}
        </select>{err('gender')}
      </label>
      <label className={label}>{t('Preferred language')}
        <select className="input mt-1" value={value.language} onChange={set('language')}>
          <option value="en">English</option><option value="te">తెలుగు</option>
        </select>
      </label>
      <label className={`${label} sm:col-span-2`}>{t('House number and street')} <span className="text-rose-600">*</span>
        <input className="input mt-1" autoComplete="street-address" required maxLength={300} value={value.address} onChange={set('address')} />{err('address')}
      </label>
      <label className={label}>{t('Area / locality')}
        <input className="input mt-1" maxLength={120} value={value.locality} onChange={set('locality')} />
      </label>
      <label className={label}>{t('PIN code')} <span className="text-rose-600">*</span>
        <input className="input mt-1" inputMode="numeric" autoComplete="postal-code" required maxLength={6} pattern="[1-9][0-9]{5}" value={value.pincode} onChange={set('pincode')} />{err('pincode')}
      </label>
      <label className={`${label} sm:col-span-2`}>{t('Ward')}
        <select className="input mt-1" value={value.ward ?? ''} onChange={set('ward')}>
          <option value="">{t('I do not know my ward')}</option>
          {wards.map((w) => <option key={w.number} value={w.number}>{w.number} – {w.name}</option>)}
        </select>{err('ward')}
      </label>
      {showEmail && (
        <label className={`${label} sm:col-span-2`}>{t('Email (optional)')}
          <input className="input mt-1" type="email" autoComplete="email" maxLength={254} value={value.email} onChange={set('email')} />
          <span className="mt-1 block text-xs font-normal text-slate-500">{t('For updates by email. You can confirm it later on your account page.')}</span>{err('email')}
        </label>
      )}
    </div>
  )
}
