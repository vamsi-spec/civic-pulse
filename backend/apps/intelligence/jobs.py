"""
Background jobs (run by the worker on a schedule, or on demand from the API / command line).
The algorithms live in analytics_engine; these functions only load data, call them, and store results.
"""

import logging
from collections import defaultdict
from datetime import timedelta

from django.db import transaction
from django.db.models import Max

from analytics_engine import duplicates as dup_engine
from analytics_engine import hotspots as hs_engine
from analytics_engine import priority
from analytics_engine import recurrence as rec_engine
from apps.complaints.models import Complaint, IssueGroup, StatusEvent
from apps.complaints.services import WorkflowError, add_event, escalate, next_code
from apps.core import clock
from apps.core.datacache import bump
from apps.core.audit import record
from apps.core.models import SystemConfig
from apps.geo.models import Ward

from .models import Alert, DuplicateCandidate, Hotspot, HotspotRun, RecurrenceLink
from .representation import recurrence_dict

log = logging.getLogger("civicpulse.jobs")
S = Complaint.Status
OPEN = Complaint.OPEN_STATUSES


def config(section, defaults=None):
    return {**(defaults or {}), **(SystemConfig.current().get(section) or {})}


# ------------------------------------------------------------------ priority
def rescore(c, *, now, weights, max_density, recurring_ids):
    """Recompute one complaint's components, score and band (does not save)."""
    ref = now if c.is_open else (c.resolved_at or c.closed_at or now)
    comps = priority.components(
        severity=c.category.severity, hours_past_due=(ref - c.due_at).total_seconds() / 3600,
        sla_hours=c.category.sla_hours, recurring=bool(c.recurrence_of_id) or c.id in recurring_ids,
        density=c.ward.density, max_density=max_density, report_count=c.report_count,
    )
    value = priority.score(comps, weights)
    band = Complaint.Priority.HIGH if c.is_escalated else priority.band(value, safety=c.is_safety)
    changed = (comps, value, band) != (c.priority_components, c.priority_score, c.priority)
    c.priority_components, c.priority_score, c.priority = comps, value, band
    return changed


def priority_context():
    return {
        "weights": SystemConfig.current().get("weights") or priority.DEFAULT_WEIGHTS,
        "max_density": Ward.objects.aggregate(m=Max("density"))["m"] or 1,
        "recurring_ids": set(
            RecurrenceLink.objects.exclude(review_status=RecurrenceLink.Review.NOT_RELATED).values_list("later_id", flat=True)
        ),
    }


def recompute_priorities(now=None, only_open=False):
    """Re-rank complaints with the current weights. Returns how many changed."""
    now = now or clock.now()
    ctx = priority_context()
    qs = Complaint.objects.select_related("category", "ward")
    if only_open:
        qs = qs.filter(status__in=OPEN)
    changed = [c for c in qs.iterator(chunk_size=500) if rescore(c, now=now, **ctx)]
    Complaint.objects.bulk_update(changed, ["priority_components", "priority_score", "priority"], batch_size=500)
    if changed:
        bump()
    log.info("priority: %s complaints re-scored", len(changed))
    return len(changed)


# ------------------------------------------------------------------ overdue and alerts
def _alert_codes(count):
    """Reserve `count` consecutive AL- codes."""
    first = int(next_code(Alert, "AL-", 3).split("-")[1])
    return [f"AL-{n:03d}" for n in range(first, first + count)]


def overdue_text(hours):
    hours = round(hours)
    return f"{round(hours / 24)} days" if hours >= 48 else f"{hours} hours"


def scan_overdue(now=None):
    """Mark complaints that passed their deadline, raise Overdue alerts, and close alerts of finished work."""
    now = now or clock.now()
    open_qs = Complaint.objects.filter(status__in=OPEN).exclude(status=S.ON_HOLD)  # on hold: the clock is paused
    newly = open_qs.filter(is_overdue=False, due_at__lt=now).update(is_overdue=True)

    # (complaint__isnull=False matters: SQL "NOT IN (…, NULL)" would match nothing)
    alerted = set(Alert.objects.filter(type=Alert.Type.OVERDUE, complaint__isnull=False)
                  .values_list("complaint_id", flat=True))
    targets = list(open_qs.filter(is_overdue=True, is_safety=False).exclude(id__in=alerted)
                   .select_related("category").order_by("due_at"))
    with transaction.atomic():
        Alert.objects.bulk_create([
            Alert(code=code, type=Alert.Type.OVERDUE, complaint=c, ward_id=c.ward_id, category_id=c.category_id,
                  created_at=c.due_at, sla_hours=c.category.sla_hours,
                  reason=f"Overdue by {overdue_text((now - c.due_at).total_seconds() / 3600)} "
                         f"(SLA {c.category.sla_hours}h)")
            for c, code in zip(targets, _alert_codes(len(targets)), strict=True)
        ])
    closed = (Alert.objects.filter(complaint__isnull=False, complaint__status__in=[S.RESOLVED, S.CLOSED, S.MERGED])
              .exclude(status=Alert.Status.RESOLVED).update(status=Alert.Status.RESOLVED, handled_at=now))
    result = {"newlyOverdue": newly, "alertsCreated": len(targets), "alertsClosed": closed}
    if newly:
        bump()
    log.info("overdue scan: %s", result)
    return result


def alert_action(*, request, alert, status):
    allowed = {Alert.Status.ACKNOWLEDGED, Alert.Status.ESCALATED, Alert.Status.RESOLVED}
    if status not in allowed:
        raise WorkflowError(f"Alert status must be one of: {', '.join(sorted(allowed))}.")
    if alert.status == Alert.Status.RESOLVED:
        raise WorkflowError("This alert is already resolved.")
    old = alert.status
    alert.status, alert.handled_by, alert.handled_at = status, request.user, clock.now()
    alert.save(update_fields=["status", "handled_by", "handled_at"])
    if status == Alert.Status.ESCALATED and alert.complaint_id and alert.complaint.is_open:
        escalate(request=request, complaint=alert.complaint, reason=f"Alert {alert.code}: {alert.reason}")
    record(request, f"Alert {status.lower()}", "Alert", alert.code, f"{alert.code}: {old} → {status}")
    return alert


# ------------------------------------------------------------------ hotspots
def run_hotspots(now=None, *, window_days=None, eps_m=None, min_samples=None):
    """Cluster recent complaints with DBSCAN, compare with the grid baseline, store as the current run."""
    now = now or clock.now()
    cfg = config("dbscan", {"epsM": 150, "minSamples": 5, "windowDays": 180})
    eps_m, min_samples = eps_m or cfg["epsM"], min_samples or cfg["minSamples"]
    window_days = window_days or cfg["windowDays"]

    rows = list(Complaint.objects.filter(created_at__gt=now - timedelta(days=window_days), created_at__lte=now)
                .exclude(status=S.MERGED).select_related("ward"))
    by_id = {c.id: c for c in rows}
    points = [{"id": c.id, "lat": c.lat, "lng": c.lng, "category": c.category_id, "ward": c.ward_id} for c in rows]
    clusters, noise = hs_engine.dbscan_clusters(points, eps_m, min_samples)
    grid = hs_engine.grid_counts(points, cell_m=250, min_count=6)

    metrics = {
        "dbscan": {"clusters": len(clusters), "noisePct": round(100 * noise / len(points), 1) if points else 0,
                   "silhouette": hs_engine.silhouette(clusters), "plantedRecovered": None},
        "grid": {"cells": len(grid), "cellSizeM": 250, "plantedRecovered": None},
        "points": len(points), "windowDays": window_days,
    }
    truth = HotspotRun.objects.filter(is_ground_truth=True).order_by("-created_at").first()
    if truth:
        ids = set(by_id)
        known = [set(h.members.values_list("id", flat=True)) & ids for h in truth.hotspots.all()]
        known = [k for k in known if k]
        centres = [(sum(by_id[i].lat for i in k) / len(k), sum(by_id[i].lng for i in k) / len(k)) for k in known]
        metrics["dbscan"]["plantedRecovered"] = f"{hs_engine.recovered(known, clusters)}/{len(known)}"
        metrics["grid"]["plantedRecovered"] = f"{hs_engine.grid_recovered(centres, grid)}/{len(known)}"

    with transaction.atomic():
        HotspotRun.objects.filter(is_current=True).update(is_current=False)
        run = HotspotRun.objects.create(method="DBSCAN", eps_m=eps_m, min_samples=min_samples, metrics=metrics,
                                        grid_baseline=grid, window_days=window_days, is_current=True)
        for i, cluster in enumerate(clusters, start=1):
            info = hs_engine.describe(cluster)
            members = [by_id[p["id"]] for p in cluster]
            open_ = [m for m in members if m.is_open]
            recent = sum(1 for m in members if m.created_at > now - timedelta(days=30))
            before = sum(1 for m in members if now - timedelta(days=60) < m.created_at <= now - timedelta(days=30))
            spot = Hotspot.objects.create(
                run=run, code=f"HS-{i:02d}", ward_id=info["ward"], center_lat=info["center"][0],
                center_lng=info["center"][1], radius_m=info["radius_m"], count=len(members),
                open_count=len(open_), overdue_count=sum(1 for m in open_ if m.is_overdue),
                dominant_category_id=info["dominant_category"], category_mix=info["category_mix"],
                earliest_due=min((m.due_at for m in open_), default=None),
                avg_priority=round(sum(m.priority_score for m in members) / len(members), 1),
                trend=round((recent - before) / max(before, 1), 2),
            )
            spot.members.set(members)
        refresh_cluster_alerts(run, now)
    log.info("hotspots: %s", metrics)
    return run


def refresh_cluster_alerts(run, now):
    """One Cluster alert per hotspot with 2+ overdue complaints; older cluster alerts are closed."""
    Alert.objects.filter(type=Alert.Type.CLUSTER).exclude(status=Alert.Status.RESOLVED).update(
        status=Alert.Status.RESOLVED, handled_at=now)
    spots = [h for h in run.hotspots.select_related("dominant_category") if h.overdue_count >= 2]
    Alert.objects.bulk_create([
        Alert(code=code, type=Alert.Type.CLUSTER, hotspot_code=h.code, ward_id=h.ward_id,
              category_id=h.dominant_category_id, created_at=now,
              reason=f"Hotspot {h.code} has {h.overdue_count} overdue complaints")
        for h, code in zip(spots, _alert_codes(len(spots)), strict=True)
    ])


# ------------------------------------------------------------------ duplicates
def _item(c):
    return {"id": c.id, "lat": c.lat, "lng": c.lng, "category": c.category_id, "created_at": c.created_at,
            "description": c.description}


def detect_duplicates_for(c):
    """Check a new complaint against nearby reports of the same category; store flagged pairs for review."""
    cfg = config("duplicate", dup_engine.DEFAULTS)
    window = timedelta(hours=cfg["maxHours"])
    nearby = list(Complaint.objects.filter(
        near(c.lat, c.lng, cfg["maxDistanceM"]), category_id=c.category_id,
        created_at__gte=c.created_at - window, created_at__lte=c.created_at + window,
    ).exclude(pk=c.pk).exclude(status=S.MERGED))
    if not nearby:
        return []
    corpus = Complaint.objects.filter(category_id=c.category_id).values_list("description", flat=True)
    vec = dup_engine.vectorizer(list(corpus))
    pairs = dup_engine.candidates_for(_item(c), [_item(o) for o in nearby], cfg["maxDistanceM"], cfg["maxHours"],
                                      cfg["minScore"], vec)
    created = []
    for p in pairs:
        if DuplicateCandidate.objects.filter(complaint_a_id=p["a"], complaint_b_id=p["b"]).exists():
            continue
        created.append(DuplicateCandidate.objects.create(
            code=next_code(DuplicateCandidate, "DP-", 3), complaint_a_id=p["a"], complaint_b_id=p["b"],
            distance_m=round(p["distance_m"]), time_gap_hours=p["gap_hours"], text_similarity=p["text_similarity"],
            score=p["score"],
        ))
    return created


def near(lat, lng, meters):
    """Quick filter before the exact distance check: PostGIS index when there is one (phase P6), else a lat/lng box."""
    from django.db.models import Q

    from apps.geo import spatial

    if spatial.has_postgis():
        return spatial.within(meters * 1.2, lat, lng)
    box = meters / 111_000 * 1.5
    return Q(lat__range=(lat - box, lat + box), lng__range=(lng - box, lng + box))


def same_issue_checker():
    """Ground truth for the synthetic data: same duplicate chain or same issue group."""
    rows = list(Complaint.objects.values_list("id", "duplicate_of_id", "group_id"))
    parent = {i: d for i, d, _ in rows}
    group = {i: g for i, _, g in rows}

    def root(i):
        for _ in range(10):
            if not parent.get(i):
                return i
            i = parent[i]
        return i

    roots = {i: root(i) for i in parent}
    return lambda a, b: roots[a] == roots[b] or (group[a] is not None and group[a] == group[b])


def evaluate_duplicates():
    """Precision / recall of the duplicate detector on all complaints, at the configured threshold."""
    cfg = config("duplicate", dup_engine.DEFAULTS)
    items = [_item(c) for c in Complaint.objects.only("id", "lat", "lng", "category", "created_at", "description")]
    pairs = dup_engine.find_pairs(items, cfg["maxDistanceM"], cfg["maxHours"], 0.0)
    same = same_issue_checker()
    positives = sum(1 for p in pairs if same(p["a"], p["b"]))
    flagged = [p for p in pairs if p["score"] >= cfg["minScore"]]
    tp = sum(1 for p in flagged if same(p["a"], p["b"]))
    return {**dup_engine.prf(tp, len(flagged), positives), "threshold": cfg["minScore"],
            "maxDistanceM": cfg["maxDistanceM"], "maxHours": cfg["maxHours"], "candidates": len(pairs)}


def review_duplicate(*, request, candidate, decision):
    if decision not in (DuplicateCandidate.Status.CONFIRMED, DuplicateCandidate.Status.REJECTED):
        raise WorkflowError("Decision must be Confirmed or Rejected.")
    if candidate.status != DuplicateCandidate.Status.PENDING:
        raise WorkflowError(f"This pair was already {candidate.status.lower()}.")
    now = clock.now()
    with transaction.atomic():
        candidate.status, candidate.reviewed_by, candidate.reviewed_at = decision, request.user, now
        candidate.save(update_fields=["status", "reviewed_by", "reviewed_at"])
        a, b = candidate.complaint_a, candidate.complaint_b
        if decision == DuplicateCandidate.Status.CONFIRMED:
            merge(request, a, b, now)
        record(request, f"Duplicate {decision.lower()}", "Duplicate", candidate.code,
               f"{candidate.code}: {a.code} and {b.code} {decision.lower()} as the same issue"
               if decision == DuplicateCandidate.Status.CONFIRMED else f"{candidate.code}: kept separate")
    return candidate


def merge(request, a, b, now):
    """b (the later report) joins a's issue group and is marked Merged; a counts one more report."""
    group = a.group or b.group
    if group is None:
        group = IssueGroup.objects.create(code=next_code(IssueGroup, "GRP-", 5))
    for c in (a, b):
        if c.group_id and c.group_id != group.id:
            Complaint.objects.filter(group_id=c.group_id).update(group=group)  # join two groups
    Complaint.objects.filter(pk__in=[a.pk, b.pk]).update(group=group)
    b.refresh_from_db()
    b.duplicate_of = a
    if b.is_open:
        b.status = S.MERGED
        add_event(b, S.MERGED, request.user, f"Duplicate of {a.code}", at=now)
    b.save()
    a.refresh_from_db()
    a.report_count = Complaint.objects.filter(group=group).count()
    rescore(a, now=now, **priority_context())
    a.save()
    StatusEvent.objects.create(complaint=a, status="Linked", at=now, by=request.user, by_name=request.user.full_name,
                               note=f"{b.code} confirmed as a duplicate report")
    from apps.complaints.rules import reporters
    from apps.notifications.services import notify

    notify(reporters(a), "merged", f"Reports combined into {a.code}",
           f"{b.code} and {a.code} describe the same problem. You will get every update on {a.code}.", complaint=a,
           sms=("merged", {"other": b.code}))


# ------------------------------------------------------------------ repeat complaints (recurrence)
def current_hotspot_areas():
    """Areas and member ids of the current hotspot run (repeat checks skip chronic hotspot areas)."""
    run = HotspotRun.objects.filter(is_current=True).order_by("-created_at").first()
    if run is None:
        return [], set()
    areas = [{"lat": h.center_lat, "lng": h.center_lng, "radius_m": h.radius_m, "category": h.dominant_category_id}
             for h in run.hotspots.all()]
    members = set(Hotspot.members.through.objects.filter(hotspot__run=run).values_list("complaint_id", flat=True))
    return areas, members


def _closed_item(c):
    return {"id": c.id, "lat": c.lat, "lng": c.lng, "category": c.category_id, "closed_at": c.closed_at}


def detect_recurrence_for(c, areas=None, members=None):
    """Link a new complaint to a recently closed one at the same place (a repair that did not hold)."""
    if c.duplicate_of_id or c.status == S.MERGED:
        return None
    cfg = config("recurrence", {"radiusM": 100, "windowsDays": list(rec_engine.WINDOWS)})
    radius, windows = cfg["radiusM"], cfg["windowsDays"]
    max_days = max(windows)
    closed = Complaint.objects.filter(
        near(c.lat, c.lng, radius), category_id=c.category_id, status=S.CLOSED, closed_at__lt=c.created_at,
        closed_at__gte=c.created_at - timedelta(days=max_days),
    ).exclude(pk=c.pk)
    if areas is None:
        areas, members = current_hotspot_areas()
    match = rec_engine.find_earlier(_item(c), [_closed_item(e) for e in closed], radius, max_days, areas, members)
    if not match:
        return None
    earlier = Complaint.objects.get(pk=match["earlier"])
    link = RecurrenceLink.objects.create(
        code=next_code(RecurrenceLink, "RC-", 3), earlier=earlier, later=c, distance_m=round(match["distance_m"]),
        gap_days=round(match["gap_days"]), window=rec_engine.window_label(match["gap_days"], windows),
        rationale=f"Same category within {round(match['distance_m'])} m, {round(match['gap_days'])} days after closure",
    )
    c.recurrence_of = earlier
    rescore(c, now=clock.now(), **priority_context())
    c.save(update_fields=["recurrence_of", "priority_components", "priority_score", "priority", "updated_at"])
    return link


def evaluate_recurrence():
    """Precision / recall of the repeat detector against the planted repeats (recurrence_of in the data)."""
    cfg = config("recurrence", {"radiusM": 100, "windowsDays": list(rec_engine.WINDOWS)})
    rows = list(Complaint.objects.only("id", "lat", "lng", "category", "created_at", "closed_at", "status",
                                       "duplicate_of", "recurrence_of"))
    truth = {(c.id, c.recurrence_of_id) for c in rows if c.recurrence_of_id}
    closed = [_closed_item(c) for c in rows if c.status == S.CLOSED and c.closed_at]
    areas, members = current_hotspot_areas()
    found = set()
    for c in rows:
        if c.duplicate_of_id:
            continue
        m = rec_engine.find_earlier(_item(c), closed, cfg["radiusM"], max(cfg["windowsDays"]), areas, members)
        if m:
            found.add((c.id, m["earlier"]))
    tp = len(found & truth)
    return {**dup_engine.prf(tp, len(found), len(truth)), "radiusM": cfg["radiusM"],
            "maxDays": max(cfg["windowsDays"])}


def review_recurrence(*, request, link, decision):
    if decision not in (RecurrenceLink.Review.CONFIRMED, RecurrenceLink.Review.NOT_RELATED):
        raise WorkflowError("Decision must be Confirmed or Not related.")
    if link.review_status != RecurrenceLink.Review.PENDING:
        raise WorkflowError(f"This link was already reviewed ({link.review_status}).")
    with transaction.atomic():
        link.review_status, link.reviewed_by = decision, request.user
        link.save(update_fields=["review_status", "reviewed_by"])
        later = link.later
        if decision == RecurrenceLink.Review.NOT_RELATED and later.recurrence_of_id == link.earlier_id:
            later.recurrence_of = None
            rescore(later, now=clock.now(), **priority_context())
            later.save(update_fields=["recurrence_of", "priority_components", "priority_score", "priority",
                                      "updated_at"])
        record(request, f"Repeat {decision.lower()}", "Complaint", later.code,
               f"{link.code}: {later.code} after {link.earlier.code} – {decision}")
    return link


def recurrence_rows():
    links = RecurrenceLink.objects.select_related("earlier", "later__ward", "reviewed_by").order_by("code")
    return [recurrence_dict(r) for r in links]
