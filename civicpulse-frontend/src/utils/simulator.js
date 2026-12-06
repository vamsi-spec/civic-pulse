// Resource allocation simulator (runs in the browser).
// Every policy sees exactly the same backlog, arrivals, crew capacity and repair times,
// so differences in the results come only from the order in which jobs are picked.
// Results are SIMULATED and depend on these assumptions.

export const REPAIR_HOURS = {
  pothole: 3, road_damage: 6, drain_blockage: 2.5, waterlogging: 4, water_leakage: 3,
  no_water: 5, streetlight: 1.5, garbage: 1, open_manhole: 2, exposed_wire: 1.5,
}

export const POLICIES = [
  { id: 'oldest', name: 'Oldest first', desc: 'First come, first served' },
  { id: 'severity', name: 'Severity first', desc: 'Most serious issue types first' },
  { id: 'safety', name: 'Safety first', desc: 'Hazards first, then oldest' },
  { id: 'civicpulse', name: 'CivicPulse score', desc: 'Safety hazards first, then highest explainable priority score' },
  { id: 'greedy', name: 'Greedy (score per hour)', desc: 'Most priority gained per crew-hour' },
  { id: 'ilp', name: 'Optimised (ILP)', desc: 'Best total priority that fits the day’s crew-hours (0/1 knapsack)' },
]

const DAY = 24

function rng(seed) {
  return () => { seed |= 0; seed = (seed + 0x6d2b79f5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296 }
}

// Priority value of a job at time t (hours since start). Same formula as the priority score.
function value(job, t) {
  const overdueRatio = Math.max(0, (t - job.due) / job.sla)
  return 30 * job.severity + 25 * Math.min(1, overdueRatio / 2) + 15 * job.population + 15 * job.recurrence + 15 * job.reports
}

// 0/1 knapsack: pick the set of jobs with the highest total value within capacity (half-hour units).
function knapsack(items, capacity) {
  const cap = Math.floor(capacity * 2)
  const n = items.length
  const w = items.map((i) => Math.max(1, Math.round(i.hours * 2)))
  const dp = Array.from({ length: n + 1 }, () => new Float64Array(cap + 1))
  for (let i = 1; i <= n; i++) {
    for (let c = 0; c <= cap; c++) {
      dp[i][c] = dp[i - 1][c]
      if (w[i - 1] <= c) dp[i][c] = Math.max(dp[i][c], dp[i - 1][c - w[i - 1]] + items[i - 1].v)
    }
  }
  const chosen = []
  for (let i = n, c = cap; i > 0; i--) if (dp[i][c] !== dp[i - 1][c]) { chosen.push(items[i - 1]); c -= w[i - 1] }
  return chosen
}

function pickJobs(policy, queue, t, capacity) {
  const scored = queue.map((j) => ({ ...j, v: value(j, t) }))
  let order
  switch (policy) {
    case 'oldest': order = scored.sort((a, b) => a.created - b.created); break
    case 'severity': order = scored.sort((a, b) => b.severity - a.severity || a.created - b.created); break
    case 'safety': order = scored.sort((a, b) => (b.safety - a.safety) || a.created - b.created); break
    case 'civicpulse': order = scored.sort((a, b) => (b.safety - a.safety) || b.v - a.v); break // safety bypasses the score, as in the real system
    case 'greedy': order = scored.sort((a, b) => b.v / b.hours - a.v / a.hours); break
    case 'ilp': {
      const candidates = scored.sort((a, b) => b.v - a.v).slice(0, 150)
      return knapsack(candidates, capacity).map((j) => j.id)
    }
    default: order = scored
  }
  const picked = []
  let used = 0
  for (const j of order) {
    if (used + j.hours <= capacity) { picked.push(j.id); used += j.hours }
    if (capacity - used < 1) break
  }
  return picked
}

/**
 * backlog: open complaints [{ id, category, createdAt, dueAt, priorityComponents, safety }]
 * history: all complaints (used to estimate daily arrival rates per category)
 * categories: [{ id, severity, slaHours, safety }]
 * params: { crews, hoursPerDay, days, demand, seeds }
 */
export function runSimulation({ backlog, history, categories, referenceDate, params }) {
  const { crews, hoursPerDay, days, demand = 1, seeds = 3 } = params
  const cat = Object.fromEntries(categories.map((c) => [c.id, c]))
  const ref = new Date(referenceDate).getTime()

  // arrival rate per category = average per day over the last 90 days
  const since = ref - 90 * DAY * 36e5
  const rate = {}
  for (const c of history) if (new Date(c.createdAt).getTime() >= since && c.status !== 'Merged') rate[c.category] = (rate[c.category] ?? 0) + 1 / 90

  const toJob = (c, created, idSuffix = '') => ({
    id: c.id + idSuffix, category: c.category, created, due: created + cat[c.category].slaHours, sla: cat[c.category].slaHours,
    hours: REPAIR_HOURS[c.category] ?? 3, severity: cat[c.category].severity, safety: cat[c.category].safety ? 1 : 0,
    population: c.priorityComponents?.population ?? 0.5, recurrence: c.priorityComponents?.recurrence ?? 0, reports: c.priorityComponents?.reports ?? 0,
  })
  const initial = backlog.map((c) => toJob(c, (new Date(c.createdAt).getTime() - ref) / 36e5))

  const results = {}
  for (const p of POLICIES) results[p.id] = { done: [], unfinishedSafety: [], backlogSeries: Array(days + 1).fill(0), endBacklog: 0, endOverdue: 0 }

  for (let s = 0; s < seeds; s++) {
    // same arrivals for every policy within a seed
    const r = rng(1000 + s)
    const arrivals = []
    for (let d = 0; d < days; d++) {
      for (const [catId, lambda] of Object.entries(rate)) {
        let n = 0, p = Math.exp(-lambda * demand), acc = p; const u = r()
        while (u > acc && n < 20) { n++; p *= (lambda * demand) / n; acc += p }
        for (let k = 0; k < n; k++) {
          const template = history.find((h) => h.category === catId) ?? { id: catId, category: catId }
          arrivals.push(toJob({ ...template, id: `SIM-${s}-${d}-${catId}-${k}` }, d * DAY + 6 + r() * 14))
        }
      }
    }
    arrivals.sort((a, b) => a.created - b.created) // every policy sees new complaints in time order
    for (const p of POLICIES) {
      let queue = initial.map((j) => ({ ...j }))
      const res = results[p.id]
      res.backlogSeries[0] += queue.length / seeds
      let ai = 0
      for (let d = 0; d < days; d++) {
        const t = d * DAY + 8
        // jobs reported before the shift starts are visible today
        while (ai < arrivals.length && arrivals[ai].created <= t) { queue.push(arrivals[ai]); ai++ }
        const picked = new Set(pickJobs(p.id, queue, t, crews * hoursPerDay))
        for (const j of queue) if (picked.has(j.id)) {
          const finish = t + j.hours
          res.done.push({ wait: finish - Math.max(j.created, 0), late: finish > j.due, safety: j.safety, created: j.created })
        }
        queue = queue.filter((j) => !picked.has(j.id))
        // arrivals during the rest of the day
        while (ai < arrivals.length && arrivals[ai].created < (d + 1) * DAY) { queue.push(arrivals[ai]); ai++ }
        res.backlogSeries[d + 1] += queue.length / seeds
      }
      const end = days * DAY
      res.endBacklog += queue.length / seeds
      res.endOverdue += queue.filter((j) => j.due < end).length / seeds
      for (const j of queue) if (j.safety) res.unfinishedSafety.push(end - Math.max(j.created, 0))
    }
  }

  const pct = (arr, q) => { if (!arr.length) return 0; const s = [...arr].sort((a, b) => a - b); return s[Math.min(s.length - 1, Math.floor(q * s.length))] }
  return POLICIES.map((p) => {
    const r = results[p.id]
    const waits = r.done.map((x) => x.wait)
    const safetyWaits = [...r.done.filter((x) => x.safety).map((x) => x.wait), ...r.unfinishedSafety]
    const fresh = r.done.filter((x) => x.created >= 0)
    return {
      ...p,
      jobsDone: Math.round(r.done.length / seeds),
      avgWaitHours: waits.reduce((a, b) => a + b, 0) / (waits.length || 1),
      p95WaitHours: pct(waits, 0.95),
      safetyWaitHours: safetyWaits.reduce((a, b) => a + b, 0) / (safetyWaits.length || 1),
      onTimeNewPct: (fresh.filter((x) => !x.late).length / (fresh.length || 1)) * 100,
      unfinishedSafety: Math.round(r.unfinishedSafety.length / seeds),
      endBacklog: Math.round(r.endBacklog),
      endOverdue: Math.round(r.endOverdue),
      backlogSeries: r.backlogSeries.map((v) => Math.round(v)),
    }
  })
}
