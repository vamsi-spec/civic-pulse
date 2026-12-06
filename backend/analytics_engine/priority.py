"""
Explainable priority score (same formula as the demo data generator).

Each component is between 0 and 1; the score is the weighted sum × 100.
    severity    category severity
    overdue     how far past the deadline, capped at 2× the SLA
    recurrence  1 if the issue came back after being closed
    population  ward density relative to the densest ward
    reports     extra reports of the same problem, capped at 4
"""

DEFAULT_WEIGHTS = {"severity": 0.3, "overdue": 0.25, "recurrence": 0.15, "population": 0.15, "reports": 0.15}
HIGH, MEDIUM = 55, 38


def components(*, severity, hours_past_due=0.0, sla_hours=24, recurring=False, density=0, max_density=1,
               report_count=1):
    overdue_ratio = max(0.0, hours_past_due / sla_hours) if sla_hours else 0.0
    return {
        "severity": round(float(severity), 2),
        "overdue": round(min(1.0, overdue_ratio / 2), 2),
        "recurrence": 1 if recurring else 0,
        "population": round(density / max_density, 2) if max_density else 0,
        "reports": round(min(1.0, (report_count - 1) / 4), 2),
    }


def score(comps, weights=None):
    weights = weights or DEFAULT_WEIGHTS
    total = sum(weights.get(k, 0) * v for k, v in comps.items())
    return round(total * 100, 1)


def band(value, *, safety=False):
    if safety or value >= HIGH:
        return "High"
    return "Medium" if value >= MEDIUM else "Low"
