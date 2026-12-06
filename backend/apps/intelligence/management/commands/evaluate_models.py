"""python manage.py evaluate_models – prints the numbers for the project report."""

from django.core.management.base import BaseCommand

from apps.forecasting import ml
from apps.forecasting.jobs import run_forecasts
from apps.intelligence import jobs


class Command(BaseCommand):
    help = "Run hotspot detection and score both detectors against the synthetic ground truth."

    def handle(self, *args, **opts):
        run = jobs.run_hotspots()
        d, g = run.metrics["dbscan"], run.metrics["grid"]
        self.stdout.write(self.style.MIGRATE_HEADING("Hotspots (DBSCAN per category vs 250 m grid)"))
        self.stdout.write(f"  points in window      {run.metrics['points']} (last {run.window_days} days)")
        self.stdout.write(f"  DBSCAN clusters       {d['clusters']}  noise {d['noisePct']}%  "
                          f"silhouette {d['silhouette']}")
        self.stdout.write(f"  planted found         DBSCAN {d['plantedRecovered']}   grid {g['plantedRecovered']}")

        m = jobs.evaluate_duplicates()
        self.stdout.write(self.style.MIGRATE_HEADING("Duplicates (distance + time + TF-IDF text score)"))
        self.stdout.write(f"  window                {m['maxDistanceM']} m, {m['maxHours']} h; "
                          f"threshold {m['threshold']}")
        self.stdout.write(f"  candidate pairs       {m['candidates']}  (same issue: {m['positives']})")
        self.stdout.write(f"  flagged               {m['flagged']}  correct {m['truePositives']}")
        self.stdout.write(f"  precision {m['precision']}   recall {m['recall']}   F1 {m['f1']}")

        r = jobs.evaluate_recurrence()
        self.stdout.write(self.style.MIGRATE_HEADING("Repeat complaints (same category, nearby, after closure)"))
        self.stdout.write(f"  rule                  within {r['radiusM']} m, up to {r['maxDays']} days after closure, "
                          "outside hotspots")
        self.stdout.write(f"  flagged               {r['flagged']}  correct {r['truePositives']} "
                          f"of {r['positives']} planted")
        self.stdout.write(f"  precision {r['precision']}   recall {r['recall']}   F1 {r['f1']}")

        self.ml_section()
        self.stdout.write(self.style.MIGRATE_HEADING("Forecasting (complaints per ward × category, MAE / RMSE)"))
        run = run_forecasts()
        if run is None:
            self.stdout.write("  skipped: not enough weeks of complaints")
            return
        p = run.payload
        self.stdout.write(f"  trained {p['split']['train']}, tested {p['split']['test']} ({run.duration_s}s)")
        for h, e in p["evaluation"].items():
            self.stdout.write(f"  next {h} days:")
            for m in e["models"]:
                mark = "  <- used" if m.get("selected") else ""
                self.stdout.write(f"    {m['model']:<22} MAE {m['mae']:.3f}   RMSE {m['rmse']:.3f}{mark}")

    def ml_section(self):
        clf = ml.train_classifier().metrics
        self.stdout.write(self.style.MIGRATE_HEADING("Category classifier (accuracy / macro-F1)"))
        self.stdout.write(f"  {clf['templates']} description templates, {clf['heldOutTemplates']} held out entirely")
        for m in clf["models"]:
            u, e = m["unseenTemplates"] or {"accuracy": float("nan")}, m["external"]
            f1 = lambda s: f"/{s['macroF1']:.3f}" if "macroF1" in s else ""  # noqa: E731
            mark = "  <- used" if m.get("selected") else ""
            self.stdout.write(f"  {m['model']:<30} unseen templates {u['accuracy']:.3f}{f1(u)}   "
                              f"hand-written ({e['n']}) {e['accuracy']:.3f}{f1(e)}{mark}")
        risk = ml.train_sla_risk().metrics
        s = risk["split"]
        self.stdout.write(self.style.MIGRATE_HEADING("Deadline risk (will it be resolved late?)"))
        self.stdout.write(f"  train {s['train']} complaints until {s['trainUntil']} (late {s['lateRateTrain']}), "
                          f"test {s['test']} from {s['testFrom']} (late {s['lateRateTest']})")
        for m in risk["models"]:
            mark = "  <- used" if m.get("selected") else ""
            self.stdout.write(f"  {m['model']:<22} ROC-AUC {m['rocAuc']:.3f}  PR-AUC {m['prAuc']:.3f}  "
                              f"Brier {m['brier']:.3f}{mark}")
