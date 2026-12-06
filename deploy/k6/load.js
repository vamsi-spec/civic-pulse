// Auth plan A2: the website uses cookie sessions; this script signs in as a machine client with Bearer tokens, so
// run it against a test server started with AUTH_ISSUE_JWT=1 (never needed in production).
// Concurrent-user load test (production phase P6). Needs k6 (https://k6.io, e.g. `winget install k6`).
//
//   k6 run -e BASE=http://localhost:8000 -e EMAIL=demo.officer@civicpulse.in -e PASSWORD=Demo@1234 deploy/k6/load.js
//
// Simulates 200 staff working at once (lists, dashboard, map) and 50 complaint submissions a minute (monsoon peak).
// Fails if p95 is over 500 ms or more than 1% of requests fail. Run it against a staging copy, never production.
import http from 'k6/http'
import { check, sleep } from 'k6'

const BASE = __ENV.BASE || 'http://localhost:8000'

export const options = {
  scenarios: {
    staff: {
      executor: 'ramping-vus', exec: 'staff', startVUs: 0,
      stages: [{ duration: '1m', target: 200 }, { duration: '3m', target: 200 }, { duration: '30s', target: 0 }],
    },
    submissions: { executor: 'constant-arrival-rate', exec: 'submit', rate: 50, timeUnit: '1m', duration: '4m', preAllocatedVUs: 5 },
  },
  thresholds: {
    'http_req_duration{kind:read}': ['p(95)<500'],
    http_req_failed: ['rate<0.01'],
  },
}

export function setup() {
  const res = http.post(`${BASE}/api/auth/login/`, JSON.stringify({ email: __ENV.EMAIL, password: __ENV.PASSWORD }),
    { headers: { 'Content-Type': 'application/json' } })
  check(res, { 'signed in': (r) => r.status === 200 })
  const citizen = __ENV.CITIZEN_EMAIL
    ? http.post(`${BASE}/api/auth/login/`, JSON.stringify({ email: __ENV.CITIZEN_EMAIL, password: __ENV.PASSWORD }),
      { headers: { 'Content-Type': 'application/json' } }).json('access')
    : null
  return { token: res.json('access'), citizen }
}

const READS = [
  '/api/complaints/?status=open&ordering=-priority_score',
  '/api/complaints/?status=open&page=2',
  '/api/analytics/kpis/?days=30',
  '/api/analytics/trend/',
  '/api/analytics/by-ward/?days=30',
  '/api/complaints/clusters/?zoom=12&status=open',
  '/api/complaints/clusters/?zoom=15&bbox=17.70,83.28,17.74,83.33',
  '/api/alerts/',
]

export function staff(data) {
  const url = READS[Math.floor(Math.random() * READS.length)]
  const res = http.get(`${BASE}${url}`, { headers: { Authorization: `Bearer ${data.token}` }, tags: { kind: 'read' } })
  check(res, { 'status 200': (r) => r.status === 200 })
  sleep(1 + Math.random() * 2) // people read the page before the next click
}

export function submit(data) {
  if (!data.citizen) return // set CITIZEN_EMAIL to include submissions
  const body = JSON.stringify({ category: 'pothole', description: 'Load test pothole near the junction', lat: 17.72 + Math.random() * 0.03, lng: 83.29 + Math.random() * 0.03 })
  const res = http.post(`${BASE}/api/complaints/`, body, { headers: { Authorization: `Bearer ${data.citizen}`, 'Content-Type': 'application/json' }, tags: { kind: 'write' } })
  check(res, { 'submitted': (r) => r.status === 201 || r.status === 429 })
}
