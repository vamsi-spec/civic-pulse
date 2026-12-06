"""Weekly forecasting job: build the ward × category × week table from the database, train, forecast, store."""

import json
import logging
import time
from pathlib import Path

import joblib
from django.conf import settings
from django.db import transaction

from analytics_engine import forecasting as engine
from apps.complaints.models import Complaint
from apps.core import clock
from apps.core.models import Category
from apps.geo.models import Ward, WeatherDay

from .models import ForecastRun, ModelVersion

log = logging.getLogger("civicpulse.forecasting")
MIN_WEEKS = 30  # need enough weeks to train on and still keep 13 for testing


def build_panel(now, weeks=52):
    complaints = [{"created_at": c[0], "ward": c[1], "category": c[2]} for c in
                  Complaint.objects.exclude(status=Complaint.Status.MERGED)
                  .values_list("created_at", "ward_id", "category_id")]
    wards = dict(Ward.objects.values_list("number", "density"))
    categories = list(Category.objects.order_by("code").values_list("code", flat=True))
    rain = dict(WeatherDay.objects.values_list("date", "rainfall_mm"))
    return engine.add_features(engine.weekly_panel(complaints, wards, categories, rain, now, weeks)), categories


def weeks_with_data(now, weeks=52):
    first = Complaint.objects.order_by("created_at").values_list("created_at", flat=True).first()
    return 0 if first is None else min(weeks, int((now - first).days // 7))


def run_forecasts(now=None, test_weeks=13):
    """Returns the new ForecastRun, or None when there is not enough history yet."""
    now = now or clock.now()
    weeks = weeks_with_data(now)
    if weeks < MIN_WEEKS:
        log.info("forecasting skipped: only %s weeks of complaints (need %s)", weeks, MIN_WEEKS)
        return None
    started = time.monotonic()
    df, categories = build_panel(now, weeks)
    shown = list(Category.objects.filter(is_safety=False, is_active=True).order_by("code")
                 .values_list("code", flat=True))
    names = dict(Ward.objects.values_list("number", "name"))
    payload, fitted = engine.forecast_payload(df, categories, names, now.isoformat(), test_weeks, shown)
    payload = json.loads(json.dumps(payload, default=str))  # dates → text for the JSON column

    folder = Path(settings.ML_MODELS_DIR)
    folder.mkdir(parents=True, exist_ok=True)
    stamp = now.strftime("%Y%m%d-%H%M")
    with transaction.atomic():
        ModelVersion.objects.filter(kind=ModelVersion.Kind.FORECAST, is_active=True).update(is_active=False)
        for h, chosen in payload["modelByHorizon"].items():
            path = ""
            if int(h) in fitted:
                path = str(folder / f"forecast_{h}d_{stamp}.joblib")
                joblib.dump(fitted[int(h)], path)
            ModelVersion.objects.create(horizon_days=int(h), algorithm=chosen, file_path=path,
                                        metrics={"models": payload["evaluation"][h]["models"],
                                                 "split": payload["split"]})
        ForecastRun.objects.filter(is_current=True).update(is_current=False)
        run = ForecastRun.objects.create(data_until=now, payload=payload, is_current=True,
                                         duration_s=round(time.monotonic() - started, 1))
    log.info("forecasts: %s wards, models %s, %.1fs", len(payload["wards"]), payload["modelByHorizon"],
             run.duration_s)
    return run


def current_forecasts():
    """The latest stored forecast, or the demo file until the first run (so screens never break)."""
    run = ForecastRun.objects.filter(is_current=True).order_by("-created_at").first()
    if run:
        return {**run.payload, "source": "server", "runAt": run.created_at.isoformat()}
    path = settings.DEMO_DATA_DIR / "forecasts.json"
    if path.exists():
        with open(path, encoding="utf-8") as f:
            return {**json.load(f), "source": "demo file (no server forecast yet)"}
    return {"wards": [], "models": [], "split": {}, "horizons": [7, 14, 30], "source": "none"}
