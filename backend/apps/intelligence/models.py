from django.conf import settings
from django.db import models

USER = settings.AUTH_USER_MODEL


class Alert(models.Model):
    class Type(models.TextChoices):
        SAFETY = "Safety"
        OVERDUE = "Overdue"
        CLUSTER = "Cluster"

    class Status(models.TextChoices):
        NEW = "New"
        ACKNOWLEDGED = "Acknowledged"
        ESCALATED = "Escalated"
        RESOLVED = "Resolved"

    code = models.CharField(max_length=20, unique=True)  # 'AL-001'
    type = models.CharField(max_length=10, choices=Type.choices, db_index=True)
    # Safety and Overdue alerts point to a complaint; Cluster alerts point to a hotspot instead.
    complaint = models.ForeignKey("complaints.Complaint", null=True, blank=True, on_delete=models.CASCADE,
                                  related_name="alerts")
    hotspot_code = models.CharField(max_length=20, blank=True)
    ward = models.ForeignKey("geo.Ward", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    category = models.ForeignKey("core.Category", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(db_index=True)
    reason = models.CharField(max_length=255)
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.NEW, db_index=True)
    sla_hours = models.PositiveIntegerField(null=True, blank=True)
    handled_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    handled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.code} {self.type} – {self.complaint.code if self.complaint_id else self.hotspot_code}"


class DuplicateCandidate(models.Model):
    """A pair of complaints that may describe the same problem, waiting for an officer's decision."""

    class Status(models.TextChoices):
        PENDING = "Pending"
        CONFIRMED = "Confirmed"
        REJECTED = "Rejected"

    code = models.CharField(max_length=20, unique=True)  # 'DP-022'
    complaint_a = models.ForeignKey("complaints.Complaint", on_delete=models.CASCADE, related_name="+")
    complaint_b = models.ForeignKey("complaints.Complaint", on_delete=models.CASCADE, related_name="+")
    distance_m = models.FloatField()
    time_gap_hours = models.FloatField()
    text_similarity = models.FloatField()
    score = models.FloatField(db_index=True)
    ground_truth = models.CharField(max_length=20, blank=True, help_text="Label from the synthetic data (evaluation)")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True)
    reviewed_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-score"]
        constraints = [models.UniqueConstraint(fields=["complaint_a", "complaint_b"], name="unique_duplicate_pair")]

    def __str__(self):
        return f"{self.code}: {self.complaint_a.code} ~ {self.complaint_b.code}"


class RecurrenceLink(models.Model):
    """A new complaint at the same place and category soon after an earlier one was closed."""

    class Review(models.TextChoices):
        PENDING = "Pending"
        CONFIRMED = "Confirmed"
        NOT_RELATED = "Not related"

    code = models.CharField(max_length=20, unique=True)  # 'RC-001'
    earlier = models.ForeignKey("complaints.Complaint", on_delete=models.CASCADE, related_name="+")
    later = models.ForeignKey("complaints.Complaint", on_delete=models.CASCADE, related_name="+")
    distance_m = models.FloatField()
    gap_days = models.FloatField()
    window = models.CharField(max_length=20)  # '7 days', '30 days', '90 days'
    rationale = models.CharField(max_length=255, blank=True)
    review_status = models.CharField(max_length=15, choices=Review.choices, default=Review.PENDING, db_index=True)
    reviewed_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["code"]

    def __str__(self):
        return f"{self.code}: {self.earlier.code} → {self.later.code}"


class HotspotRun(models.Model):
    """One execution of hotspot detection. Only the latest run (is_current) is shown on screens."""

    created_at = models.DateTimeField(auto_now_add=True)
    method = models.CharField(max_length=20, default="DBSCAN")
    eps_m = models.FloatField(default=150)
    min_samples = models.PositiveIntegerField(default=5)
    metrics = models.JSONField(default=dict, blank=True)
    grid_baseline = models.JSONField(default=list, blank=True)
    window_days = models.PositiveIntegerField(default=180)
    is_current = models.BooleanField(default=True, db_index=True)
    is_ground_truth = models.BooleanField(default=False, help_text="Planted hotspots from the synthetic data")

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.method} run {self.created_at:%Y-%m-%d %H:%M}"


class Hotspot(models.Model):
    run = models.ForeignKey(HotspotRun, on_delete=models.CASCADE, related_name="hotspots")
    code = models.CharField(max_length=20)  # 'HS-02', unique within a run
    ward = models.ForeignKey("geo.Ward", null=True, blank=True, on_delete=models.SET_NULL, related_name="hotspots")
    center_lat = models.FloatField()
    center_lng = models.FloatField()
    radius_m = models.FloatField()
    count = models.PositiveIntegerField()
    open_count = models.PositiveIntegerField(default=0)
    overdue_count = models.PositiveIntegerField(default=0)
    dominant_category = models.ForeignKey("core.Category", null=True, blank=True, on_delete=models.SET_NULL)
    category_mix = models.JSONField(default=dict, blank=True)
    earliest_due = models.DateTimeField(null=True, blank=True)
    avg_priority = models.FloatField(default=0)
    trend = models.FloatField(default=0)
    members = models.ManyToManyField("complaints.Complaint", blank=True, related_name="hotspots")

    class Meta:
        ordering = ["run", "-count"]
        constraints = [models.UniqueConstraint(fields=["run", "code"], name="unique_hotspot_code_per_run")]

    def __str__(self):
        return f"{self.code} ({self.count} complaints)"
