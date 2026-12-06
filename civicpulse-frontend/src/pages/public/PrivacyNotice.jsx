import { Link } from 'react-router-dom'
import { ArrowLeft, ShieldCheck } from 'lucide-react'
import Logo from '../../components/ui/Logo'
import { useData } from '../../hooks'
import { getPrivacyInfo } from '../../services'
import { useLang } from '../../i18n'
import LanguageSwitch from '../../i18n/LanguageSwitch'

// Privacy notice (DPDP Act 2023 s.5 and DPDP Rules 2025 r.3): plain language, English and Telugu,
// shown before a citizen gives consent. Numbers and contacts come from the server so they always match.
const years = (days) => Math.round(days / 365)

const TEXT = {
  en: (i) => [
    ['Who we are', `CivicPulse is the complaint system of the Greater Visakhapatnam Municipal Corporation (GVMC). GVMC decides why and how your personal data is used (it is the "Data Fiduciary" under the Digital Personal Data Protection Act, 2023).`],
    ['What we collect', 'Your mobile number (to sign you in and send updates), your name, and the language you choose. For each complaint: the place on the map, the description, photos you add, messages you send and your rating. We also keep a record of sign-ins and actions for security.'],
    ['Why we use it', 'Only to register and resolve your complaints, to contact you about them, to keep the city\'s record of work done, and to plan services (for planning, data is counted without names). We do not sell your data or use it for advertising.'],
    ['Who can see it', 'The ward officer for the area, and the field worker assigned to your complaint, can see your name and mobile number. Reviewers, the Commissioner and other staff see the complaint without your identity. Public pages and maps never show who reported a problem.'],
    ['How long we keep it', `Your name and mobile number are removed from a complaint ${years(i.retention.personalDetailsDaysAfterClosure)} years after it is closed; the complaint itself stays as a municipal record without your identity. The log of text messages is kept for ${i.retention.messageLogDays} days and read notifications for ${i.retention.notificationDays} days. Encrypted backups are deleted after 35 days, so anything removed from the system is also gone from the backups within 35 days.`],
    ['Your rights', `You can see and download all your data, correct it, delete your account, make a complaint about how your data is handled, and nominate someone to act for you. Use "Your data and privacy" on the Account page, or write to the Grievance Officer below. We answer within ${i.responseDays} days.`],
    ['Withdrawing consent', 'You can withdraw your consent at any time by deleting your account. Complaints you already made stay on record without your name and number. Withdrawing does not affect anything done before.'],
    ['Keeping it safe', 'Data is stored in India, sent only over encrypted connections, and every staff action is recorded in a log that cannot be changed unnoticed. If a breach affects you, we will tell you and the Data Protection Board of India.'],
  ],
  te: (i) => [
    ['మేము ఎవరు', 'CivicPulse గ్రేటర్ విశాఖపట్నం మున్సిపల్ కార్పొరేషన్ (GVMC) ఫిర్యాదుల వ్యవస్థ. మీ వ్యక్తిగత సమాచారాన్ని ఎందుకు, ఎలా ఉపయోగించాలో GVMC నిర్ణయిస్తుంది (డిజిటల్ వ్యక్తిగత డేటా రక్షణ చట్టం, 2023 ప్రకారం "డేటా ఫిడ్యూషియరీ").'],
    ['మేము సేకరించేది', 'మీ మొబైల్ నంబర్ (సైన్ ఇన్ చేయడానికి, అప్‌డేట్‌లు పంపడానికి), మీ పేరు, మీరు ఎంచుకున్న భాష. ప్రతి ఫిర్యాదుకు: మ్యాప్‌లో ప్రదేశం, వివరణ, మీరు జోడించిన ఫోటోలు, మీరు పంపిన సందేశాలు, మీ రేటింగ్. భద్రత కోసం సైన్ ఇన్‌లు, చర్యల రికార్డు కూడా ఉంచుతాం.'],
    ['ఎందుకు ఉపయోగిస్తాం', 'మీ ఫిర్యాదులను నమోదు చేసి పరిష్కరించడానికి, వాటి గురించి మిమ్మల్ని సంప్రదించడానికి, నగరం చేసిన పనుల రికార్డు ఉంచడానికి, సేవల ప్రణాళిక కోసం (ప్రణాళికకు పేర్లు లేకుండా లెక్కిస్తాం) మాత్రమే. మీ డేటాను అమ్మము, ప్రకటనలకు ఉపయోగించము.'],
    ['ఎవరు చూడగలరు', 'ఆ ప్రాంత వార్డు అధికారి, మీ ఫిర్యాదుకు కేటాయించిన క్షేత్ర సిబ్బంది మీ పేరు, మొబైల్ నంబర్ చూడగలరు. పరిశీలకులు, కమిషనర్, ఇతర సిబ్బంది మీ గుర్తింపు లేకుండా ఫిర్యాదును మాత్రమే చూస్తారు. పబ్లిక్ పేజీలు, మ్యాప్‌లు ఫిర్యాదు చేసిన వ్యక్తిని ఎప్పుడూ చూపించవు.'],
    ['ఎంత కాలం ఉంచుతాం', `ఫిర్యాదు ముగిసిన ${years(i.retention.personalDetailsDaysAfterClosure)} సంవత్సరాల తర్వాత దాని నుండి మీ పేరు, మొబైల్ నంబర్ తొలగిస్తాం; ఫిర్యాదు మీ గుర్తింపు లేకుండా మున్సిపల్ రికార్డుగా ఉంటుంది. SMS లాగ్ ${i.retention.messageLogDays} రోజులు, చదివిన నోటిఫికేషన్లు ${i.retention.notificationDays} రోజులు ఉంచుతాం. ఎన్‌క్రిప్ట్ చేసిన బ్యాకప్‌లు 35 రోజుల తర్వాత తొలగించబడతాయి, కాబట్టి వ్యవస్థ నుండి తొలగించిన సమాచారం 35 రోజుల్లో బ్యాకప్‌ల నుండి కూడా పోతుంది.`],
    ['మీ హక్కులు', `మీ డేటా మొత్తాన్ని చూడవచ్చు, డౌన్‌లోడ్ చేయవచ్చు, సరిచేయవచ్చు, మీ ఖాతాను తొలగించవచ్చు, మీ డేటా వినియోగంపై ఫిర్యాదు చేయవచ్చు, మీ తరఫున వ్యవహరించడానికి ఒకరిని నియమించవచ్చు. ఖాతా పేజీలోని "మీ డేటా & గోప్యత" ఉపయోగించండి, లేదా కింది గ్రీవెన్స్ అధికారికి రాయండి. ${i.responseDays} రోజుల్లో సమాధానం ఇస్తాం.`],
    ['సమ్మతి ఉపసంహరణ', 'మీ ఖాతాను తొలగించడం ద్వారా ఎప్పుడైనా మీ సమ్మతిని ఉపసంహరించుకోవచ్చు. మీరు ఇప్పటికే చేసిన ఫిర్యాదులు మీ పేరు, నంబర్ లేకుండా రికార్డులో ఉంటాయి. ఉపసంహరణ ముందు జరిగిన వాటిపై ప్రభావం చూపదు.'],
    ['భద్రత', 'డేటా భారతదేశంలోనే నిల్వ చేయబడుతుంది, ఎన్‌క్రిప్ట్ చేసిన కనెక్షన్ల ద్వారా మాత్రమే పంపబడుతుంది, ప్రతి సిబ్బంది చర్య మార్చలేని లాగ్‌లో నమోదవుతుంది. ఏదైనా డేటా ఉల్లంఘన మీపై ప్రభావం చూపితే, మీకు మరియు భారత డేటా రక్షణ బోర్డుకు తెలియజేస్తాం.'],
  ],
}

export default function PrivacyNotice() {
  const { t, lang } = useLang()
  const info = useData(getPrivacyInfo)
  const i = info.data
  const o = i?.grievanceOfficer
  return (
    <div className="min-h-screen bg-white">
      <header className="border-b border-line">
        <div className="mx-auto flex h-16 max-w-3xl items-center justify-between px-5">
          <Logo /><LanguageSwitch />
        </div>
      </header>
      <main id="main" className="mx-auto max-w-3xl px-5 py-10">
        <Link to="/" className="inline-flex items-center gap-1.5 text-sm text-muted hover:text-navy-900"><ArrowLeft className="h-4 w-4" />{t('Back to home')}</Link>
        <h1 className="mt-4 flex items-center gap-2 text-3xl font-bold text-navy-900"><ShieldCheck className="h-7 w-7 text-teal-600" />{t('Privacy notice')}</h1>
        {i && <p className="mt-2 text-sm text-muted">{t('Version {v}', { v: i.version })}</p>}
        {!i ? <p className="mt-6 text-muted">{t('Loading…')}</p> : (
          <>
            <div className="mt-8 space-y-7">
              {TEXT[lang === 'te' ? 'te' : 'en'](i).map(([h, body]) => (
                <section key={h}>
                  <h2 className="text-lg font-semibold text-navy-900">{h}</h2>
                  <p className="mt-1.5 leading-relaxed text-slate-700">{body}</p>
                </section>
              ))}
            </div>
            <section className="mt-10 rounded-lg border border-line bg-canvas p-5">
              <h2 className="text-lg font-semibold text-navy-900">{t('Grievance Officer')}</h2>
              <p className="mt-2 text-slate-700">{o.name}<br />{o.designation}<br />{o.address}</p>
              <p className="mt-2 text-slate-700">
                <a className="font-semibold text-teal-700 hover:underline" href={`mailto:${o.email}`}>{o.email}</a>
                {o.phone && <> · <a className="font-semibold text-teal-700 hover:underline" href={`tel:${o.phone}`}>{o.phone}</a></>}
              </p>
              <p className="mt-3 text-sm text-muted">{t('If you are not satisfied with the answer, you can complain to the Data Protection Board of India.')}</p>
            </section>
          </>
        )}
      </main>
    </div>
  )
}
