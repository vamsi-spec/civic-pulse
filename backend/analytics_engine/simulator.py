"""
Resource allocation simulator (server version of the browser's src/utils/simulator.js).

Every policy sees exactly the same backlog, arrivals, crew capacity and repair times, so differences in
the results come only from the order in which jobs are picked. Results are SIMULATED and depend on
these assumptions. The random generator (mulberry32) and the Poisson draws match the JavaScript version,
so both give the same numbers for the same inputs.

Policies: oldest first, severity first, safety first, CivicPulse score, greedy (score per crew-hour), and an
optimised policy that picks the set of jobs with the highest total priority that fits the day's crew-hours
(a 0/1 knapsack). The optimised policy is solved as an integer linear programme with PuLP/CBC when available,
otherwise by exact dynamic programming – both give an optimal plan.
"""

from math import exp, floor

REPAIR_HOURS = {
    "pothole": 3, "road_damage": 6, "drain_blockage": 2.5, "waterlogging": 4, "water_leakage": 3,
    "no_water": 5, "streetlight": 1.5, "garbage": 1, "open_manhole": 2, "exposed_wire": 1.5,
}
POLICIES = [
    {"id": "oldest", "name": "Oldest first", "desc": "First come, first served"},
    {"id": "severity", "name": "Severity first", "desc": "Most serious issue types first"},
    {"id": "safety", "name": "Safety first", "desc": "Hazards first, then oldest"},
    {"id": "civicpulse", "name": "CivicPulse score",
     "desc": "Safety hazards first, then highest explainable priority score"},
    {"id": "greedy", "name": "Greedy (score per hour)", "desc": "Most priority gained per crew-hour"},
    {"id": "ilp", "name": "Optimised (ILP)",
     "desc": "Best total priority that fits the day’s crew-hours (0/1 knapsack)"},
]
DAY = 24
M32 = 0xFFFFFFFF


def mulberry32(seed):
    """Same 32-bit generator as the JavaScript version."""
    state = [seed & M32]

    def imul(a, b):
        return (a * b) & M32

    def nxt():
        s = state[0] = (state[0] + 0x6D2B79F5) & M32
        t = imul(s ^ (s >> 15), 1 | s)
        t = ((t + imul(t ^ (t >> 7), 61 | t)) & M32) ^ t
        return ((t ^ (t >> 14)) & M32) / 4294967296

    return nxt


def value(job, t):
    """Priority value of a job at time t (hours from the start). Same formula as the priority score."""
    overdue_ratio = max(0, (t - job["due"]) / job["sla"])
    return (30 * job["severity"] + 25 * min(1, overdue_ratio / 2) + 15 * job["population"]
            + 15 * job["recurrence"] + 15 * job["reports"])


def knapsack_dp(items, capacity):
    """Exact 0/1 knapsack in half-hour units (same as the JavaScript version)."""
    cap = floor(capacity * 2)
    w = [max(1, js_round(i["hours"] * 2)) for i in items]
    n = len(items)
    dp = [[0.0] * (cap + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        wi, vi, prev, row = w[i - 1], items[i - 1]["v"], dp[i - 1], dp[i]
        for c in range(cap + 1):
            row[c] = prev[c]
            if wi <= c and prev[c - wi] + vi > row[c]:
                row[c] = prev[c - wi] + vi
    chosen, c = [], cap
    for i in range(n, 0, -1):
        if dp[i][c] != dp[i - 1][c]:
            chosen.append(items[i - 1])
            c -= w[i - 1]
    return chosen


def knapsack_ilp(items, capacity):
    """Same problem as an integer linear programme: maximise Σ v·x subject to Σ w·x ≤ capacity, x ∈ {0,1}."""
    import pulp

    cap = floor(capacity * 2)
    w = [max(1, js_round(i["hours"] * 2)) for i in items]
    prob = pulp.LpProblem("crew_day", pulp.LpMaximize)
    x = [pulp.LpVariable(f"x{k}", cat="Binary") for k in range(len(items))]
    prob += pulp.lpSum(i["v"] * xk for i, xk in zip(items, x, strict=True))
    prob += pulp.lpSum(wk * xk for wk, xk in zip(w, x, strict=True)) <= cap
    prob.solve(pulp.PULP_CBC_CMD(msg=False))
    return [i for i, xk in zip(items, x, strict=True) if (xk.value() or 0) > 0.5]


def ilp_available():
    try:
        import pulp

        return pulp.PULP_CBC_CMD(msg=False).available()
    except Exception:
        return False


def pick_jobs(policy, queue, t, capacity, solver="auto"):
    scored = [{**j, "v": value(j, t)} for j in queue]
    if policy == "ilp":
        candidates = sorted(scored, key=lambda j: -j["v"])[:150]
        use_ilp = solver == "ilp" or (solver == "auto" and ilp_available())
        chosen = knapsack_ilp(candidates, capacity) if use_ilp else knapsack_dp(candidates, capacity)
        return [j["id"] for j in chosen]
    keys = {
        "oldest": lambda j: j["created"],
        "severity": lambda j: (-j["severity"], j["created"]),
        "safety": lambda j: (-j["safety"], j["created"]),
        "civicpulse": lambda j: (-j["safety"], -j["v"]),  # safety bypasses the score, as in the real system
        "greedy": lambda j: -j["v"] / j["hours"],
    }
    order = sorted(scored, key=keys[policy]) if policy in keys else scored
    picked, used = [], 0.0
    for j in order:
        if used + j["hours"] <= capacity:
            picked.append(j["id"])
            used += j["hours"]
        if capacity - used < 1:
            break
    return picked


def js_round(x):
    return floor(x + 0.5)


def _parse_ms(iso):
    from datetime import datetime

    return datetime.fromisoformat(str(iso).replace("Z", "+00:00")).timestamp() * 1000


def run_simulation(backlog, history, categories, reference_date, params, solver="auto"):
    """backlog: open complaints [{id, category, createdAt, priorityComponents}]
    history: all complaints (estimates daily arrivals per category), in the same order as the frontend list
    categories: [{id, severity, slaHours, safety}]; params: {crews, hoursPerDay, days, demand, seeds}"""
    crews, hours_per_day, days = params["crews"], params["hoursPerDay"], params["days"]
    demand, seeds = params.get("demand", 1), params.get("seeds", 3)
    cat = {c["id"]: c for c in categories}
    ref = _parse_ms(reference_date)

    since = ref - 90 * DAY * 36e5  # arrival rate per category = average per day over the last 90 days
    rate = {}
    for c in history:
        if _parse_ms(c["createdAt"]) >= since and c.get("status") != "Merged":
            rate[c["category"]] = rate.get(c["category"], 0) + 1 / 90
    template = {}
    for h in history:
        template.setdefault(h["category"], h)

    def to_job(c, created, job_id):
        k, pc = cat[c["category"]], c.get("priorityComponents") or {}
        return {"id": job_id, "category": c["category"], "created": created, "due": created + k["slaHours"],
                "sla": k["slaHours"], "hours": REPAIR_HOURS.get(c["category"], 3), "severity": k["severity"],
                "safety": 1 if k["safety"] else 0, "population": pc.get("population", 0.5),
                "recurrence": pc.get("recurrence", 0), "reports": pc.get("reports", 0)}

    initial = [to_job(c, (_parse_ms(c["createdAt"]) - ref) / 36e5, c["id"]) for c in backlog]
    results = {p["id"]: {"done": [], "unfinishedSafety": [], "backlogSeries": [0.0] * (days + 1),
                         "endBacklog": 0.0, "endOverdue": 0.0} for p in POLICIES}

    for s in range(seeds):
        r = mulberry32(1000 + s)
        arrivals = []
        for d in range(days):
            for cat_id, lam in rate.items():
                n, p, u = 0, exp(-lam * demand), r()
                acc = p
                while u > acc and n < 20:
                    n += 1
                    p *= (lam * demand) / n
                    acc += p
                for k in range(n):
                    base = template.get(cat_id, {"id": cat_id, "category": cat_id})
                    arrivals.append(to_job(base, d * DAY + 6 + r() * 14, f"SIM-{s}-{d}-{cat_id}-{k}"))
        arrivals.sort(key=lambda j: j["created"])  # every policy sees arrivals in time order
        for pol in POLICIES:
            queue = [dict(j) for j in initial]
            res = results[pol["id"]]
            res["backlogSeries"][0] += len(queue) / seeds
            ai = 0
            for d in range(days):
                t = d * DAY + 8
                while ai < len(arrivals) and arrivals[ai]["created"] <= t:  # reported before the shift starts
                    queue.append(arrivals[ai])
                    ai += 1
                picked = set(pick_jobs(pol["id"], queue, t, crews * hours_per_day, solver))
                for j in queue:
                    if j["id"] in picked:
                        finish = t + j["hours"]
                        res["done"].append({"wait": finish - max(j["created"], 0), "late": finish > j["due"],
                                            "safety": j["safety"], "created": j["created"]})
                queue = [j for j in queue if j["id"] not in picked]
                while ai < len(arrivals) and arrivals[ai]["created"] < (d + 1) * DAY:
                    queue.append(arrivals[ai])
                    ai += 1
                res["backlogSeries"][d + 1] += len(queue) / seeds
            end = days * DAY
            res["endBacklog"] += len(queue) / seeds
            res["endOverdue"] += sum(1 for j in queue if j["due"] < end) / seeds
            res["unfinishedSafety"] += [end - max(j["created"], 0) for j in queue if j["safety"]]

    def pct(arr, q):
        if not arr:
            return 0
        s = sorted(arr)
        return s[min(len(s) - 1, floor(q * len(s)))]

    out = []
    for p in POLICIES:
        r = results[p["id"]]
        waits = [x["wait"] for x in r["done"]]
        safety_waits = [x["wait"] for x in r["done"] if x["safety"]] + r["unfinishedSafety"]
        fresh = [x for x in r["done"] if x["created"] >= 0]
        out.append({
            **p,
            "jobsDone": js_round(len(r["done"]) / seeds),
            "avgWaitHours": sum(waits) / (len(waits) or 1),
            "p95WaitHours": pct(waits, 0.95),
            "safetyWaitHours": sum(safety_waits) / (len(safety_waits) or 1),
            "onTimeNewPct": (sum(1 for x in fresh if not x["late"]) / (len(fresh) or 1)) * 100,
            "unfinishedSafety": js_round(len(r["unfinishedSafety"]) / seeds),
            "endBacklog": js_round(r["endBacklog"]),
            "endOverdue": js_round(r["endOverdue"]),
            "backlogSeries": [js_round(v) for v in r["backlogSeries"]],
        })
    return out
