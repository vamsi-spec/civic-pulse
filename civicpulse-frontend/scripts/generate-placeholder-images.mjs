// Draws simple illustrated "photos" for each complaint category (before + after repair).
// They are clearly illustrations, labelled "Demo photo", so nothing is mistaken for a real image.
import fs from 'node:fs'

const dirs = ['public/images/categories', 'public/images/evidence']
dirs.forEach((d) => fs.mkdirSync(d, { recursive: true }))

const frame = (inner, label, tint) => `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 300" width="400" height="300">
<defs><linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${tint}"/><stop offset="1" stop-color="#F1F5F9"/></linearGradient></defs>
<rect width="400" height="300" fill="url(#sky)"/>
<rect x="0" y="150" width="400" height="150" fill="#9CA3AF"/>
<rect x="0" y="150" width="400" height="10" fill="#6B7280"/>
<g fill="#CBD5E1"><rect x="20" y="70" width="60" height="80"/><rect x="95" y="50" width="50" height="100"/><rect x="300" y="60" width="80" height="90"/></g>
<g fill="#E2E8F0"><rect x="30" y="80" width="10" height="12"/><rect x="55" y="80" width="10" height="12"/><rect x="105" y="62" width="10" height="12"/><rect x="125" y="62" width="10" height="12"/><rect x="315" y="72" width="12" height="12"/><rect x="345" y="72" width="12" height="12"/></g>
<g stroke="#F8FAFC" stroke-width="5" stroke-dasharray="26 18"><line x1="0" y1="232" x2="400" y2="232"/></g>
${inner}
<rect x="10" y="10" rx="8" width="${label.length * 7.4 + 22}" height="24" fill="#0B1F4D" opacity="0.85"/>
<text x="21" y="26" font-family="Inter,Arial,sans-serif" font-size="12" font-weight="600" fill="#fff">${label}</text>
<text x="390" y="290" text-anchor="end" font-family="Inter,Arial,sans-serif" font-size="10" fill="#fff" opacity="0.9">Demo photo · illustration</text>
</svg>`

const scenes = {
  pothole: {
    before: `<ellipse cx="200" cy="215" rx="70" ry="22" fill="#374151"/><ellipse cx="200" cy="212" rx="55" ry="15" fill="#60A5FA" opacity=".55"/><ellipse cx="290" cy="265" rx="30" ry="10" fill="#374151"/>`,
    after: `<ellipse cx="200" cy="215" rx="72" ry="24" fill="#1F2937" opacity=".85"/><ellipse cx="290" cy="265" rx="32" ry="11" fill="#1F2937" opacity=".85"/>`,
  },
  road_damage: {
    before: `<path d="M120 170 L160 200 L140 230 L190 260 L170 300" stroke="#1F2937" stroke-width="5" fill="none"/><path d="M160 200 L210 190 L250 215" stroke="#1F2937" stroke-width="4" fill="none"/><path d="M260 165 L240 190 L280 230" stroke="#1F2937" stroke-width="4" fill="none"/><polygon points="300,250 360,240 380,300 290,300" fill="#78716C"/>`,
    after: `<rect x="110" y="168" width="290" height="132" fill="#4B5563"/><g stroke="#F8FAFC" stroke-width="5" stroke-dasharray="26 18"><line x1="110" y1="232" x2="400" y2="232"/></g>`,
  },
  drain_blockage: {
    before: `<rect x="0" y="270" width="400" height="30" fill="#57534E"/><rect x="0" y="276" width="400" height="18" fill="#65A30D" opacity=".7"/><g fill="#F59E0B"><circle cx="60" cy="282" r="8"/><circle cx="140" cy="286" r="6"/><rect x="200" y="276" width="22" height="12" rx="3" fill="#EF4444"/><circle cx="300" cy="283" r="9" fill="#FDE68A"/></g>`,
    after: `<rect x="0" y="270" width="400" height="30" fill="#57534E"/><rect x="0" y="280" width="400" height="12" fill="#38BDF8" opacity=".8"/>`,
  },
  waterlogging: {
    before: `<rect x="0" y="175" width="400" height="125" fill="#3B82F6" opacity=".55"/><path d="M0 190 Q50 182 100 190 T200 190 T300 190 T400 190" stroke="#BFDBFE" stroke-width="3" fill="none"/><path d="M0 230 Q50 222 100 230 T200 230 T300 230 T400 230" stroke="#BFDBFE" stroke-width="3" fill="none"/><rect x="250" y="190" width="70" height="30" rx="8" fill="#DC2626"/>`,
    after: `<rect x="60" y="250" width="40" height="12" rx="3" fill="#1F2937"/><rect x="300" y="250" width="40" height="12" rx="3" fill="#1F2937"/><ellipse cx="180" cy="270" rx="40" ry="6" fill="#60A5FA" opacity=".4"/>`,
  },
  water_leakage: {
    before: `<rect x="0" y="195" width="400" height="18" fill="#64748B"/><rect x="190" y="190" width="24" height="28" fill="#475569"/><g fill="#38BDF8"><path d="M202 220 q-6 14 0 22 q6 -8 0 -22z"/><path d="M220 214 q-6 14 0 22 q6 -8 0 -22z"/><path d="M186 216 q-6 14 0 22 q6 -8 0 -22z"/></g><ellipse cx="202" cy="262" rx="90" ry="18" fill="#60A5FA" opacity=".6"/>`,
    after: `<rect x="0" y="195" width="400" height="18" fill="#64748B"/><rect x="186" y="188" width="32" height="32" rx="4" fill="#0F766E"/>`,
  },
  no_water: {
    before: `<rect x="160" y="150" width="14" height="70" fill="#64748B"/><path d="M174 160 h40 v18" stroke="#64748B" stroke-width="12" fill="none"/><rect x="190" y="245" width="50" height="45" rx="6" fill="#F59E0B"/><rect x="250" y="250" width="40" height="40" rx="6" fill="#EF4444"/><rect x="110" y="250" width="40" height="40" rx="6" fill="#3B82F6"/>`,
    after: `<rect x="160" y="150" width="14" height="70" fill="#64748B"/><path d="M174 160 h40 v18" stroke="#64748B" stroke-width="12" fill="none"/><path d="M214 182 v60" stroke="#38BDF8" stroke-width="6"/><rect x="190" y="245" width="50" height="45" rx="6" fill="#F59E0B"/>`,
  },
  streetlight: {
    before: `<rect x="0" y="0" width="400" height="300" fill="#0F172A" opacity=".55"/><rect x="196" y="60" width="8" height="180" fill="#475569"/><path d="M200 60 h40" stroke="#475569" stroke-width="6"/><rect x="232" y="56" width="26" height="10" rx="3" fill="#334155"/>`,
    after: `<rect x="0" y="0" width="400" height="300" fill="#0F172A" opacity=".45"/><polygon points="236,66 254,66 300,240 190,240" fill="#FDE68A" opacity=".45"/><rect x="196" y="60" width="8" height="180" fill="#475569"/><path d="M200 60 h40" stroke="#475569" stroke-width="6"/><rect x="232" y="56" width="26" height="10" rx="3" fill="#FACC15"/>`,
  },
  garbage: {
    before: `<rect x="150" y="180" width="80" height="80" rx="6" fill="#15803D"/><g fill="#1F2937"><circle cx="160" cy="185" r="20"/><circle cx="195" cy="178" r="22"/><circle cx="240" cy="250" r="18"/><circle cx="270" cy="262" r="16"/><circle cx="120" cy="255" r="15"/></g><g fill="#E5E7EB"><circle cx="215" cy="190" r="12"/><circle cx="255" cy="270" r="10"/></g>`,
    after: `<rect x="150" y="180" width="80" height="80" rx="6" fill="#15803D"/><rect x="146" y="176" width="88" height="10" rx="3" fill="#166534"/>`,
  },
  open_manhole: {
    before: `<ellipse cx="200" cy="230" rx="55" ry="20" fill="#111827"/><ellipse cx="200" cy="230" rx="55" ry="20" fill="none" stroke="#4B5563" stroke-width="5"/><polygon points="300,250 315,200 330,250" fill="#F97316"/><rect x="306" y="215" width="18" height="6" fill="#fff"/>`,
    after: `<ellipse cx="200" cy="230" rx="55" ry="20" fill="#374151"/><g stroke="#1F2937" stroke-width="3"><line x1="160" y1="230" x2="240" y2="230"/><line x1="200" y1="212" x2="200" y2="248"/></g>`,
  },
  exposed_wire: {
    before: `<rect x="120" y="40" width="10" height="200" fill="#57534E"/><path d="M125 70 Q200 200 260 120" stroke="#111827" stroke-width="4" fill="none"/><path d="M125 90 Q180 240 230 250" stroke="#111827" stroke-width="4" fill="none"/><polygon points="232,240 244,248 236,250 248,262 230,254 238,252" fill="#FACC15"/>`,
    after: `<rect x="120" y="40" width="10" height="200" fill="#57534E"/><path d="M125 70 Q260 90 400 70" stroke="#111827" stroke-width="4" fill="none"/><rect x="110" y="140" width="30" height="40" rx="4" fill="#64748B"/>`,
  },
}

for (const [cat, sc] of Object.entries(scenes)) {
  fs.writeFileSync(`public/images/categories/${cat}.svg`, frame(sc.before, 'Citizen photo', '#BAE6FD'))
  fs.writeFileSync(`public/images/evidence/${cat}-before.svg`, frame(sc.before, 'BEFORE', '#BAE6FD'))
  fs.writeFileSync(`public/images/evidence/${cat}-after.svg`, frame(sc.after, 'AFTER', '#BAE6FD'))
}
console.log('Placeholder images written')
