// Exports the CivicPulse-VSKP demo dataset as flat CSV files + a data dictionary.
// Output: public/dataset/  (downloadable from the Dataset page)
// Run: npm run export-dataset   (after npm run generate-data)

import fs from 'node:fs'
import path from 'node:path'

const IN = path.resolve('public/data'), OUT = path.resolve('public/dataset')
fs.mkdirSync(OUT, { recursive: true })
const read = (f) => JSON.parse(fs.readFileSync(path.join(IN, f), 'utf8'))
const esc = (v) => { const s = v == null ? '' : Array.isArray(v) ? v.join(';') : String(v); return /[",\n;]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s }
const toCsv = (rows, cols) => [cols.join(','), ...rows.map((r) => cols.map((c) => esc(typeof c === 'string' ? r[c] : '')).join(','))].join('\n')
const write = (name, rows, cols) => { fs.writeFileSync(path.join(OUT, name), '﻿' + toCsv(rows, cols)); return { file: name, rows: rows.length, columns: cols.length, bytes: fs.statSync(path.join(OUT, name)).size } }

const complaints = read('complaints.json'), wardsGeo = read('wards.geojson'), weather = read('weather.json')
const evidence = read('evidence.json'), dups = read('duplicates.json'), recs = read('recurrences.json'), hs = read('hotspots.json')
const users = read('users.json'), cats = read('categories.json'), depts = read('departments.json'), meta = read('meta.json')

const files = []

// 1. complaints (one row per complaint, personal data replaced with pseudonyms)
const cRows = complaints.map((c) => ({
  complaint_id: c.id, category: c.category, department: c.department, description: c.description,
  latitude: c.lat, longitude: c.lng, ward_no: c.ward, ward_name: c.wardName, source_channel: c.source,
  created_at: c.createdAt, sla_due_at: c.dueAt, resolved_at: c.resolvedAt, closed_at: c.closedAt, status: c.status,
  resolution_hours: c.resolutionHours, is_overdue: c.overdue ? 1 : 0, is_safety: c.safety ? 1 : 0,
  group_id: c.groupId, report_count: c.reportCount, duplicate_of: c.duplicateOf, recurrence_of: c.recurrenceOf, hotspot_id: c.hotspotId,
  priority_score: c.priorityScore, priority_level: c.priority,
  pc_severity: c.priorityComponents.severity, pc_overdue: c.priorityComponents.overdue, pc_recurrence: c.priorityComponents.recurrence,
  pc_population: c.priorityComponents.population, pc_reports: c.priorityComponents.reports,
  rainfall_mm_day: c.context?.rainfallMmDay, rainfall_mm_3day: c.context?.rainfallMm3Day, temp_max_c: c.context?.tempMaxC,
  ward_population: c.context?.wardPopulation, ward_density_per_km2: c.context?.wardDensity,
  photo_file: c.photo, photo_source: c.photoCredit?.sourceName ?? 'Illustration', photo_license: c.photoCredit?.license ?? '', photo_author: c.photoCredit?.author ?? '',
  assigned_staff_id: users.find((u) => u.name === c.assignedTo)?.id ?? '', is_synthetic: 1,
}))
files.push(write('complaints.csv', cRows, Object.keys(cRows[0])))

// 2. status history (one row per status change)
const hRows = complaints.flatMap((c) => c.history.map((h, i) => ({ complaint_id: c.id, seq: i + 1, status: h.status, changed_at: h.at, actor_type: i === 0 ? 'citizen' : h.status === 'Closed' || h.status === 'Reopened' ? 'reviewer' : ['Assigned', 'Merged'].includes(h.status) ? 'officer' : 'field_staff', note: h.note })))
files.push(write('status_history.csv', hRows, Object.keys(hRows[0])))

// 3. wards
const wRows = wardsGeo.features.map((f) => ({ ward_no: f.properties.number, ward_name: f.properties.name, zone: f.properties.zone, population: f.properties.population, area_km2: f.properties.areaKm2, density_per_km2: f.properties.density, boundary_wkt: `POLYGON((${f.geometry.coordinates[0].map(([x, y]) => `${x} ${y}`).join(', ')}))` }))
files.push(write('wards.csv', wRows, Object.keys(wRows[0])))

// 4. weather
const weRows = weather.filter((w) => !w.forecast).map((w) => ({ date: w.date, rainfall_mm: w.rainfallMm, temp_max_c: w.tempMax, humidity_pct: w.humidity }))
files.push(write('weather_daily.csv', weRows, Object.keys(weRows[0])))

// 5. evidence
const eRows = evidence.map((e) => ({ evidence_id: e.id, complaint_id: e.complaintId, before_photo: e.beforePhoto, after_photo: e.afterPhoto, before_taken_at: e.beforeAt, after_taken_at: e.afterAt, gps_lat: e.gps[0], gps_lng: e.gps[1], distance_from_complaint_m: e.distanceFromComplaintM, check_location_ok: e.checks.locationOk ? 1 : 0, check_time_order_ok: e.checks.timeOrderOk ? 1 : 0, check_exif_present: e.checks.exifPresent ? 1 : 0, review_status: e.status, notes: e.notes }))
files.push(write('evidence.csv', eRows, Object.keys(eRows[0])))

// 6–8. ground truth labels (what the generator planted, used to evaluate the algorithms)
const gtDup = complaints.filter((c) => c.duplicateOf).map((c) => ({ complaint_id: c.id, true_duplicate_of: c.duplicateOf }))
files.push(write('ground_truth_duplicates.csv', gtDup, ['complaint_id', 'true_duplicate_of']))
const gtRec = recs.map((r) => ({ earlier_complaint_id: r.earlierId, later_complaint_id: r.laterId, category: r.category, gap_days: r.gapDays, distance_m: r.distanceM }))
files.push(write('ground_truth_recurrences.csv', gtRec, Object.keys(gtRec[0])))
const gtHs = hs.hotspots.map((h) => ({ hotspot_id: h.id, ward_no: h.ward, center_lat: h.center[0], center_lng: h.center[1], dominant_category: h.dominantCategory, member_count: h.count }))
files.push(write('ground_truth_hotspots.csv', gtHs, Object.keys(gtHs[0])))

// 9. candidate pairs produced by the duplicate detector (for evaluation)
const dRows = dups.map((d) => ({ pair_id: d.id, complaint_a: d.a, complaint_b: d.b, distance_m: d.distanceM, time_gap_hours: d.timeGapHours, text_similarity: d.textSimilarity, score: d.score, ground_truth: d.groundTruth }))
files.push(write('duplicate_candidates.csv', dRows, Object.keys(dRows[0])))

// 10. lookups
files.push(write('categories.csv', cats.map((c) => ({ category: c.id, name: c.name, department: c.dept, severity: c.severity, sla_hours: c.slaHours, is_safety: c.safety ? 1 : 0 })), ['category', 'name', 'department', 'severity', 'sla_hours', 'is_safety']))
files.push(write('departments.csv', depts.map((d) => ({ department: d.id, name: d.name })), ['department', 'name']))

// Data dictionary
const DICT = [
  ['complaints.csv', 'complaint_id', 'string', 'Unique ID, format CP-AP-NNNNN'],
  ['complaints.csv', 'category', 'string', 'Issue type (see categories.csv)'],
  ['complaints.csv', 'department', 'string', 'Responsible department (see departments.csv)'],
  ['complaints.csv', 'description', 'string', 'Citizen description (synthetic, template-based)'],
  ['complaints.csv', 'latitude / longitude', 'float', 'WGS84 location of the issue'],
  ['complaints.csv', 'ward_no / ward_name', 'int / string', 'Ward containing the point'],
  ['complaints.csv', 'source_channel', 'string', 'Mobile App, Web Portal, Call Centre, Ward Secretariat'],
  ['complaints.csv', 'created_at', 'ISO datetime', 'When the complaint was registered'],
  ['complaints.csv', 'sla_due_at', 'ISO datetime', 'created_at + category SLA hours'],
  ['complaints.csv', 'resolved_at / closed_at', 'ISO datetime', 'Field completion / reviewer verification (blank if not yet)'],
  ['complaints.csv', 'status', 'string', 'Open, Assigned, In Progress, Resolved, Closed, Reopened, Merged'],
  ['complaints.csv', 'resolution_hours', 'float', 'resolved_at − created_at in hours'],
  ['complaints.csv', 'is_overdue', '0/1', '1 if resolved (or still open) after sla_due_at'],
  ['complaints.csv', 'is_safety', '0/1', 'Public-safety category (open manhole, exposed wire)'],
  ['complaints.csv', 'group_id / report_count', 'string / int', 'Duplicate group and number of reports in it'],
  ['complaints.csv', 'duplicate_of', 'string', 'Ground truth: original complaint this one duplicates'],
  ['complaints.csv', 'recurrence_of', 'string', 'Ground truth: earlier closed complaint this one repeats'],
  ['complaints.csv', 'hotspot_id', 'string', 'Ground truth: planted hotspot this complaint belongs to'],
  ['complaints.csv', 'priority_score / priority_level', 'float / string', 'Explainable score 0–100 and High/Medium/Low'],
  ['complaints.csv', 'pc_*', 'float 0–1', 'Priority components: severity, overdue, recurrence, population, reports'],
  ['complaints.csv', 'rainfall_mm_day', 'float', 'Rainfall in Visakhapatnam on the day the complaint was reported (mm)'],
  ['complaints.csv', 'rainfall_mm_3day', 'float', 'Total rainfall over the previous 3 days (mm), the value that drives demand in the generator'],
  ['complaints.csv', 'temp_max_c', 'float', 'Maximum temperature that day (°C)'],
  ['complaints.csv', 'ward_population / ward_density_per_km2', 'int', 'Population and density of the complaint\'s ward'],
  ['complaints.csv', 'photo_file', 'string', 'Path of the photo attached to the complaint'],
  ['complaints.csv', 'photo_source / photo_license / photo_author', 'string', 'Wikimedia Commons, Team photo or Illustration, with licence and author for attribution'],
  ['complaints.csv', 'assigned_staff_id', 'string', 'Pseudonymous staff ID (no real persons)'],
  ['complaints.csv', 'is_synthetic', '0/1', 'Always 1 in this dataset'],
  ['status_history.csv', 'complaint_id, seq, status, changed_at, actor_type, note', 'mixed', 'Full append-only status trail'],
  ['wards.csv', 'ward_no, ward_name, zone, population, area_km2, density_per_km2, boundary_wkt', 'mixed', 'Demo ward polygons (25 wards) with population'],
  ['weather_daily.csv', 'date, rainfall_mm, temp_max_c, humidity_pct', 'mixed', 'Daily weather for Visakhapatnam'],
  ['evidence.csv', 'evidence_id … review_status', 'mixed', 'Before/after repair evidence with automatic checks'],
  ['ground_truth_*.csv', '—', 'mixed', 'Labels planted by the generator; used only for evaluation'],
  ['duplicate_candidates.csv', 'pair_id … ground_truth', 'mixed', 'Pairs scored by the duplicate detector with the true label'],
]
fs.writeFileSync(path.join(OUT, 'data_dictionary.csv'), '﻿' + ['file,field,type,description', ...DICT.map((r) => r.map(esc).join(','))].join('\n'))
files.push({ file: 'data_dictionary.csv', rows: DICT.length, columns: 4, bytes: fs.statSync(path.join(OUT, 'data_dictionary.csv')).size })

// Quality checks recorded in the manifest
const ids = new Set(complaints.map((c) => c.id))
const inBox = complaints.filter((c) => c.lat > 17.54 && c.lat < 17.95 && c.lng > 82.99 && c.lng < 83.47).length // GVMC limits
const quality = {
  uniqueIds: ids.size === complaints.length,
  missingCoordinates: complaints.filter((c) => c.lat == null || c.lng == null).length,
  coordinatesInsideCity: inBox,
  missingCreatedAt: complaints.filter((c) => !c.createdAt).length,
  resolvedBeforeCreated: complaints.filter((c) => c.resolvedAt && c.resolvedAt < c.createdAt).length,
  historyStartsWithSubmitted: complaints.every((c) => c.history[0]?.status === 'Submitted'),
  closedWithoutResolvedAt: complaints.filter((c) => c.status === 'Closed' && !c.resolvedAt).length,
}
const manifest = { name: 'CivicPulse-VSKP synthetic grievance dataset', version: '1.0', generatedAt: meta.generatedAt, seed: meta.seed, city: meta.city, period: { from: complaints[0].createdAt.slice(0, 10), to: complaints.at(-1).createdAt.slice(0, 10) }, weatherSource: meta.weatherSource ?? 'synthetic', license: 'CC BY 4.0 (synthetic data, no real persons)', files, quality }
fs.writeFileSync(path.join(OUT, 'manifest.json'), JSON.stringify(manifest, null, 2))
console.log('Dataset exported to public/dataset')
console.table(files.map((f) => ({ file: f.file, rows: f.rows, cols: f.columns, KB: Math.round(f.bytes / 1024) })))
console.log('Quality checks:', quality)
