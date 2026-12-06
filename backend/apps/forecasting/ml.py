"""
The two ML models (phase B6.4): category classifier and deadline-risk model.
Training stores a joblib file and a ModelVersion row; prediction loads the active model once per process.
"""

import logging
from pathlib import Path

import joblib
from django.conf import settings
from django.db import transaction
from django.db.models import Q

from analytics_engine import classifier as clf_engine
from analytics_engine import sla_risk as risk_engine
from apps.complaints.models import Complaint
from apps.core import clock
from apps.core.models import Category

from .models import ModelVersion

log = logging.getLogger("civicpulse.ml")
K = ModelVersion.Kind
_loaded = {}  # ModelVersion id → loaded object


def _save(kind, algorithm, metrics, obj):
    folder = Path(settings.ML_MODELS_DIR)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{kind}_{clock.now():%Y%m%d-%H%M%S}.joblib"
    joblib.dump(obj, path)
    with transaction.atomic():
        ModelVersion.objects.filter(kind=kind, is_active=True).update(is_active=False)
        return ModelVersion.objects.create(kind=kind, horizon_days=0, algorithm=algorithm, metrics=metrics,
                                           file_path=str(path), is_active=True)


def active(kind):
    """(ModelVersion, loaded model) or (None, None)."""
    version = ModelVersion.objects.filter(kind=kind, is_active=True).order_by("-created_at").first()
    if version is None or not Path(version.file_path).exists():
        return None, None
    if version.id not in _loaded:
        _loaded.clear() if len(_loaded) > 6 else None
        _loaded[version.id] = joblib.load(version.file_path)
    return version, _loaded[version.id]


# ------------------------------------------------------------------ category classifier
def train_classifier():
    texts, labels = zip(*Complaint.objects.values_list("description", "category_id"), strict=True)
    metrics = clf_engine.evaluate(list(texts), list(labels))
    model = clf_engine.train(texts, labels)
    version = _save(K.CLASSIFIER, "TF-IDF (words + characters) + logistic regression", metrics, model)
    log.info("classifier trained: %s", metrics["models"][-1])
    return version


def classify(text, k=3):
    version, model = active(K.CLASSIFIER)
    if model is None:
        version = train_classifier()  # first use: a few seconds
        version, model = active(K.CLASSIFIER)
    names = dict(Category.objects.values_list("code", "name"))
    return {"suggestions": [{**s, "name": names.get(s["category"], s["category"])}
                            for s in clf_engine.suggest(model, text, k)],
            "model": version.algorithm, "modelVersion": version.id,
            "externalAccuracy": version.metrics["models"][-1]["external"]["accuracy"]}


# ------------------------------------------------------------------ deadline risk
def _categories():
    return {c.code: {"sla_hours": c.sla_hours, "safety": c.is_safety} for c in Category.objects.all()}


def _row(c):
    return {"code": c.code, "created_at": c.created_at, "due_at": c.due_at, "resolved_at": c.resolved_at,
            "is_overdue": c.is_overdue, "status": c.status, "category": c.category_id,
            "department": c.department_id, "ward": c.ward_id, "source": c.source, "rain_3day": c.rainfall_mm_3day}


def train_sla_risk(now=None):
    now = now or clock.now()
    rows = [_row(c) for c in Complaint.objects.exclude(status=Complaint.Status.MERGED)]
    df = risk_engine.frame(rows, _categories(), now)
    models, split, best = risk_engine.evaluate(df)
    bundle = risk_engine.fit(df, best["model"])
    version = _save(K.SLA_RISK, best["model"], {"models": models, "split": split}, bundle)
    log.info("deadline-risk trained: %s", best)
    return version


def sla_risk_for(c):
    version, bundle = active(K.SLA_RISK)
    if bundle is None:
        return None
    started_before = Q(created_at__lt=c.created_at) & (Q(resolved_at__isnull=True) | Q(resolved_at__gt=c.created_at))
    others = Complaint.objects.exclude(status=Complaint.Status.MERGED).exclude(pk=c.pk).filter(started_before)
    backlog = {"dept_backlog": [others.filter(department_id=c.department_id).count()],
               "ward_backlog": [others.filter(ward_id=c.ward_id).count()]}
    row = risk_engine.frame([_row(c)], _categories(), clock.now(), backlog)
    p, reasons, method = risk_engine.explain(bundle, row)
    chosen = next(m for m in version.metrics["models"] if m.get("selected"))
    outcome = None
    if c.resolved_at:
        outcome = "resolved late" if c.resolved_at > c.due_at else "resolved on time"
    elif c.is_overdue:
        outcome = "overdue now"
    return {"complaintId": c.code, "probability": round(p, 3), "level": risk_engine.level(p), "reasons": reasons,
            "method": method, "model": version.algorithm, "rocAuc": chosen["rocAuc"],
            "trainedAt": version.created_at.isoformat(), "outcome": outcome,
            "note": "Measured on held-out complaints, this model is only slightly better than chance (ROC-AUC "
                    f"{chosen['rocAuc']}); on the demo data most delays were generated at random. "
                    "Treat it as a prototype."}
