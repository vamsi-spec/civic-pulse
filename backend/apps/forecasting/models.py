from django.db import models


class ModelVersion(models.Model):
    """A trained model saved to disk (joblib), with the scores it got on the held-out data."""

    class Kind(models.TextChoices):
        FORECAST = "forecast", "Ward forecast"
        CLASSIFIER = "classifier", "Category classifier"
        SLA_RISK = "sla_risk", "Deadline risk"

    kind = models.CharField(max_length=20, choices=Kind.choices, default=Kind.FORECAST, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    horizon_days = models.PositiveIntegerField()
    algorithm = models.CharField(max_length=100)
    metrics = models.JSONField(default=dict, help_text="MAE / RMSE of every model compared for this horizon")
    file_path = models.CharField(max_length=255, blank=True, help_text="Empty when a baseline was the best")
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["-created_at", "horizon_days"]

    def __str__(self):
        what = f"{self.horizon_days}-day" if self.kind == self.Kind.FORECAST else self.get_kind_display()
        return f"{self.algorithm} {what} ({self.created_at:%Y-%m-%d})"


class ForecastRun(models.Model):
    """One weekly forecast for every ward × category, stored in the shape the screens read."""

    created_at = models.DateTimeField(auto_now_add=True)
    data_until = models.DateTimeField(help_text="Complaints up to this moment were used")
    payload = models.JSONField()
    duration_s = models.FloatField(default=0)
    is_current = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Forecast {self.created_at:%Y-%m-%d %H:%M}"
