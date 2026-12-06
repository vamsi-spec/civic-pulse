import { useMemo } from 'react'
import { Link } from 'react-router-dom'
import Logo from '../../components/ui/Logo'
import CityMap, { GVMC_CENTER } from '../../components/map/CityMap'
import { useData } from '../../hooks'
import { getByWard, getHotspots, getPublicSummary, getWardsGeo, isLive, isProduction } from '../../services'
import { useLang } from '../../i18n'
import LanguageSwitch from '../../i18n/LanguageSwitch'

const OPEN_LABEL = 'Sign in'

const PROBLEMS = [
  ['Complaints are handled one at a time', 'Twelve reports about the same flooded street become twelve separate tickets.'],
  ['The same faults come back', 'A pothole marked "resolved" is reported again two weeks later, and nobody connects the two.'],
  ['Priorities are hard to explain', 'Age of the complaint decides the order, not danger, repeat failures or how many people are affected.'],
  ['Problems are found late', 'Drains are cleared after the street floods, not before the forecast rain.'],
  ['Some wards are under-served', 'Wards that report less, or wait longer, are not visible in case-by-case tracking.'],
  ['Crews are planned by habit', 'There is no way to compare how a different allocation would change waiting times.'],
]

const STEPS = [
  ['Collect', 'Complaints with location, time and status history, joined with rainfall and ward population.'],
  ['Analyse', 'Find hotspots, group duplicate reports, link repeat failures and track deadlines.'],
  ['Predict', 'Estimate which wards and issue types are likely to rise in the next 7 to 30 days.'],
  ['Recommend', 'Rank work with a score that shows its reasons, and suggest preventive actions for review.'],
]

const AUDIENCES = [
  ['Citizens', ['Report an issue with a photo and a map pin', 'Track progress with a complaint ID']],
  ['Ward officers', ['City map with ward density and hotspots', 'Duplicate review and an explainable priority queue', 'Overdue and public-safety alerts']],
  ['Field staff and reviewers', ['Assigned jobs with directions', 'Before and after photos with time and location checks', 'Approve, request more evidence, or reopen']],
  ['Commissioner', ['7 to 30-day ward risk forecasts', 'Crew allocation simulator', 'Issue relationships and service fairness across wards']],
]

const TEAM = [
  ['Danda Murali Krishna', 'A23126510069'],
  ['Bonu Jyotiraditya', 'A23126510082'],
  ['Kalla Jahnavi Devi', 'A23126510084'],
  ['Kottapalli Vamsi', 'A23126510092'],
  ['Peddinti Vamsi Krishna', 'A23126510107'],
]

function HeroMap() {
  const { t } = useLang()
  const geo = useData(getWardsGeo)
  // live/production: the public summary (no sign-in needed); demo: computed from the demo files
  const pub = useData(() => (isLive ? getPublicSummary()
    : Promise.all([getByWard({ days: 90 }), getHotspots()]).then(([w, h]) => ({ wards: w, hotspots: h.hotspots, synthetic: true }))), [])
  const values = useMemo(() => pub.data && Object.fromEntries(pub.data.wards.map((w) => [w.ward, w.count])), [pub.data])
  const total = pub.data?.wards.reduce((s, w) => s + w.count, 0)
  return (
    <figure className="overflow-hidden rounded-lg border border-line bg-white">
      {geo.data && values && pub.data
        ? <CityMap wardsGeo={geo.data} wardValues={values} hotspots={pub.data.hotspots} showComplaints={false} height={440} center={GVMC_CENTER} zoom={11} />
        : <div className="h-[440px] animate-pulse bg-slate-100" />}
      <figcaption className="flex flex-wrap items-center justify-between gap-2 border-t border-line px-4 py-2.5 text-xs text-muted">
        <span>{pub.data ? t('{n} complaints in the last 90 days, Visakhapatnam', { n: (total ?? 0).toLocaleString('en-IN') }) : t('Loading map')}</span>
        <span className="flex items-center gap-3">
          <span className="flex items-center gap-1.5"><span className="h-2.5 w-6 rounded-sm" style={{ background: 'linear-gradient(90deg,#FFFFB2,#FD8D3C,#B10026)' }} />{t('fewer to more')}</span>
          <span className="flex items-center gap-1.5"><span className="h-3 w-3 rounded-full border-2 border-dashed border-navy-900" />{t('hotspot')}</span>
        </span>
      </figcaption>
    </figure>
  )
}

export default function Landing() {
  const { t } = useLang()
  return (
    <div className="bg-white text-navy-800">
      <header className="sticky top-0 z-30 border-b border-line bg-white/95 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-5">
          <Logo />
          <nav className="hidden items-center gap-7 text-sm text-muted md:flex">
            <a href="#problem" className="hover:text-navy-900">{t('Problem')}</a>
            <a href="#how" className="hover:text-navy-900">{t('How it works')}</a>
            <a href="#who" className="hover:text-navy-900">{t("Who it's for")}</a>
            {!isProduction && <a href="#team" className="hover:text-navy-900">Team</a>}
          </nav>
          <span className="flex items-center gap-2"><LanguageSwitch /><Link to="/login" className="btn-primary py-2">{t(OPEN_LABEL)}</Link></span>
        </div>
      </header>

      <section className="mx-auto grid max-w-6xl items-center gap-10 px-5 py-14 lg:grid-cols-[5fr_7fr] lg:py-20">
        <div>
          <h1 className="text-[2.6rem] font-bold leading-[1.1] tracking-tight text-navy-900 md:text-5xl">
            {t('See where civic problems are building up, before they flood the inbox.')}
          </h1>
          <p className="mt-5 max-w-lg text-lg leading-relaxed text-muted">
            {t('CivicPulse reads municipal complaints together instead of one by one. It shows hotspots, ranks work with reasons you can check, verifies repairs with photos, and warns about wards likely to see more problems next week.')}
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Link to="/login" className="btn-primary px-5 py-3 text-base">{t(OPEN_LABEL)}</Link>
            <a href="#how" className="btn-outline px-5 py-3 text-base">{t('How it works')}</a>
          </div>
        </div>
        <HeroMap />
      </section>

      <section id="problem" className="border-t border-line bg-canvas">
        <div className="mx-auto max-w-6xl px-5 py-16">
          <h2 className="section-title max-w-2xl">{t("Grievance portals register complaints well. They don't show the pattern.")}</h2>
          <dl className="mt-10 grid gap-x-12 gap-y-8 md:grid-cols-2 lg:grid-cols-3">
            {PROBLEMS.map(([title, d]) => (
              <div key={title} className="border-l-2 border-rose-300 pl-4">
                <dt className="font-semibold text-navy-900">{t(title)}</dt>
                <dd className="mt-1 text-sm leading-relaxed text-muted">{t(d)}</dd>
              </div>
            ))}
          </dl>
        </div>
      </section>

      <section id="how" className="mx-auto max-w-6xl px-5 py-16">
        <h2 className="section-title">{t('How it works')}</h2>
        <ol className="mt-10 grid gap-8 md:grid-cols-4">
          {STEPS.map(([title, d], i) => (
            <li key={title} className="relative">
              <div className="flex items-center gap-3">
                <span className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-teal-600 text-sm font-bold text-white">{i + 1}</span>
                {i < STEPS.length - 1 && <span className="hidden h-px flex-1 bg-line md:block" />}
              </div>
              <h3 className="mt-4 text-lg font-semibold text-navy-900">{t(title)}</h3>
              <p className="mt-1 text-sm leading-relaxed text-muted">{t(d)}</p>
            </li>
          ))}
        </ol>
        <p className="mt-12 max-w-3xl border-l-2 border-teal-600 pl-4 text-sm leading-relaxed text-navy-700">
          {t('Every output is labelled as an observed record, an analytical signal or a simulated result. Forecasts and matches are prompts for an officer to review, not decisions, and the system never replaces field inspection or emergency response.')}
        </p>
      </section>

      <section id="who" className="border-t border-line bg-canvas">
        <div className="mx-auto max-w-6xl px-5 py-16">
          <h2 className="section-title">{t('One system, four kinds of users')}</h2>
          <div className="mt-10 grid gap-px overflow-hidden rounded-lg border border-line bg-line md:grid-cols-2 lg:grid-cols-4">
            {AUDIENCES.map(([who, items]) => (
              <div key={who} className="bg-white p-6">
                <h3 className="font-semibold text-navy-900">{t(who)}</h3>
                <ul className="mt-3 space-y-2 text-sm text-muted">
                  {items.map((it) => <li key={it} className="flex gap-2"><span className="mt-2 h-1 w-1 shrink-0 rounded-full bg-slate-400" />{t(it)}</li>)}
                </ul>
              </div>
            ))}
          </div>
        </div>
      </section>

      {!isProduction && <section id="team" className="mx-auto max-w-6xl px-5 py-16">
        <h2 className="section-title">Team</h2>
        <p className="mt-2 text-muted">Department of Computer Science and Engineering, Anil Neerukonda Institute of Technology and Sciences, 2023–27 batch.</p>
        <div className="mt-8 grid gap-10 md:grid-cols-[2fr_1fr]">
          <table className="w-full text-sm">
            <tbody className="divide-y divide-line border-y border-line">
              {TEAM.map(([n, r]) => <tr key={r}><td className="py-3 font-medium text-navy-900">{n}</td><td className="py-3 text-right text-muted tabular-nums">{r}</td></tr>)}
            </tbody>
          </table>
          <div>
            <p className="text-sm text-muted">Project guide</p>
            <p className="mt-1 text-lg font-semibold text-navy-900">Mrs. Y. Padma Sri</p>
            <p className="text-sm text-muted">Assistant Professor, CSE</p>
          </div>
        </div>
      </section>}

      <footer className="border-t border-line">
        <div className="mx-auto flex max-w-6xl flex-col gap-3 px-5 py-8 text-sm text-muted md:flex-row md:items-center md:justify-between">
          <Logo />
          <p>{t('Municipal grievance intelligence for Visakhapatnam.')}</p>
          <span className="flex gap-4"><Link to="/privacy" className="hover:underline">{t('Privacy notice')}</Link><Link to="/login" className="font-semibold text-teal-700 hover:underline">{t(OPEN_LABEL)}</Link></span>
        </div>
      </footer>
    </div>
  )
}
