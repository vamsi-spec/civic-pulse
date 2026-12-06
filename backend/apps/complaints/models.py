from django.conf import settings
from django.db import models

USER = settings.AUTH_USER_MODEL


class IssueGroup(models.Model):
    """Complaints confirmed to describe the same problem (from duplicate review) share a group."""

    code = models.CharField(max_length=20, unique=True)  # 'GRP-00030'
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["code"]

    def __str__(self):
        return self.code


class Complaint(models.Model):
    class Status(models.TextChoices):
        OPEN = "Open"
        ASSIGNED = "Assigned"
        IN_PROGRESS = "In Progress"
        ON_HOLD = "On Hold"  # waiting for the citizen or another agency; the deadline clock pauses
        RESOLVED = "Resolved"
        CLOSED = "Closed"
        REOPENED = "Reopened"
        MERGED = "Merged"

    class Priority(models.TextChoices):
        HIGH = "High"
        MEDIUM = "Medium"
        LOW = "Low"

    class Source(models.TextChoices):
        MOBILE_APP = "Mobile App"
        WEB_PORTAL = "Web Portal"
        CALL_CENTRE = "Call Centre"
        WARD_SECRETARIAT = "Ward Secretariat"

    OPEN_STATUSES = (Status.OPEN, Status.ASSIGNED, Status.IN_PROGRESS, Status.ON_HOLD, Status.REOPENED)

    code = models.CharField(max_length=20, unique=True)  # 'CP-AP-00003'
    category = models.ForeignKey("core.Category", on_delete=models.PROTECT, related_name="complaints")
    department = models.ForeignKey("core.Department", on_delete=models.PROTECT, related_name="complaints")
    description = models.TextField()

    # location
    lat = models.FloatField()
    lng = models.FloatField()
    ward = models.ForeignKey("geo.Ward", on_delete=models.PROTECT, related_name="complaints")
    address = models.CharField(max_length=200, blank=True)

    # who reported it (citizen account if known, otherwise only the name/phone given)
    citizen = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="complaints")
    citizen_name = models.CharField(max_length=120)
    citizen_phone = models.CharField(max_length=20, blank=True)
    source = models.CharField(max_length=20, choices=Source.choices, default=Source.WEB_PORTAL)

    # photo: uploaded file (live) or a path into the frontend's public folder (seeded demo data)
    photo = models.ImageField(upload_to="complaints/%Y/%m/", null=True, blank=True)
    photo_url = models.CharField(max_length=200, blank=True)
    photo_credit = models.JSONField(default=dict, blank=True)

    # workflow
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN, db_index=True)
    officer = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="ward_complaints")
    assigned_to = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="jobs")
    created_at = models.DateTimeField(db_index=True)
    due_at = models.DateTimeField(db_index=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    resolution_hours = models.FloatField(null=True, blank=True)
    is_overdue = models.BooleanField(default=False, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    # intelligence outputs
    priority = models.CharField(max_length=10, choices=Priority.choices, default=Priority.LOW, db_index=True)
    priority_score = models.FloatField(default=0)
    priority_components = models.JSONField(default=dict, blank=True)
    is_safety = models.BooleanField(default=False, db_index=True)
    is_escalated = models.BooleanField(default=False)
    # production workflow (P3): escalation ladder, pause while on hold, citizen feedback
    escalation_level = models.PositiveSmallIntegerField(default=0, db_index=True)  # 1 officer, 2 dept head, 3 commr
    escalated_at = models.DateTimeField(null=True, blank=True)
    on_hold_since = models.DateTimeField(null=True, blank=True)
    paused_hours = models.FloatField(default=0)
    citizen_rating = models.PositiveSmallIntegerField(null=True, blank=True)  # 1 to 5
    citizen_feedback = models.CharField(max_length=500, blank=True)
    rated_at = models.DateTimeField(null=True, blank=True)
    reopen_count = models.PositiveSmallIntegerField(default=0)
    report_count = models.PositiveIntegerField(default=1)
    group = models.ForeignKey(IssueGroup, null=True, blank=True, on_delete=models.SET_NULL, related_name="complaints")
    duplicate_of = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="duplicates"
    )
    recurrence_of = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="recurrences"
    )

    # context features captured when the complaint was filed (used by forecasting / ML)
    rainfall_mm_day = models.FloatField(null=True, blank=True)
    rainfall_mm_3day = models.FloatField(null=True, blank=True)
    temp_max_c = models.FloatField(null=True, blank=True)
    ward_population = models.PositiveIntegerField(null=True, blank=True)
    ward_density = models.PositiveIntegerField(null=True, blank=True)

    is_synthetic = models.BooleanField(default=False, help_text="True for generated demo data")
    personal_data_removed_at = models.DateTimeField(null=True, blank=True,
                                                    help_text="When the reporter's name and phone were removed")

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["ward", "status"]),
            models.Index(fields=["category", "created_at"]),
            models.Index(fields=["department", "status"]),
        ]

    def __str__(self):
        return f"{self.code} – {self.category_id}"

    @property
    def is_open(self):
        return self.status in self.OPEN_STATUSES


class StatusEvent(models.Model):
    """One step in a complaint's timeline (Submitted, Assigned, In Progress, ...)."""

    complaint = models.ForeignKey(Complaint, on_delete=models.CASCADE, related_name="history")
    status = models.CharField(max_length=20)
    at = models.DateTimeField()
    by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    by_name = models.CharField(max_length=120)
    note = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["complaint", "at"]

    def __str__(self):
        return f"{self.complaint.code}: {self.status} @ {self.at:%Y-%m-%d %H:%M}"


class ComplaintNote(models.Model):
    """A note on a complaint: internal (staff only) or a comment the citizen can see and answer."""

    complaint = models.ForeignKey(Complaint, on_delete=models.CASCADE, related_name="notes")
    author = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    author_name = models.CharField(max_length=120)
    author_role = models.CharField(max_length=20, blank=True)
    text = models.TextField()
    internal = models.BooleanField(default=True)
    created_at = models.DateTimeField()

    class Meta:
        ordering = ["complaint", "created_at", "id"]

    def __str__(self):
        return f"{self.complaint_id}: {self.text[:40]}"


class Evidence(models.Model):
    """Before/after photos uploaded by field staff, with automatic checks, waiting for a reviewer."""

    class Status(models.TextChoices):
        PENDING = "Pending Review"
        APPROVED = "Approved"
        REOPENED = "Reopened"
        MORE_REQUESTED = "More Evidence Requested"

    code = models.CharField(max_length=20, unique=True)  # 'EV-001'
    complaint = models.ForeignKey(Complaint, on_delete=models.CASCADE, related_name="evidence")
    staff = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="evidence_uploads")
    staff_name = models.CharField(max_length=120)
    before_photo = models.ImageField(upload_to="evidence/%Y/%m/", null=True, blank=True)
    after_photo = models.ImageField(upload_to="evidence/%Y/%m/", null=True, blank=True)
    before_photo_url = models.CharField(max_length=200, blank=True)
    after_photo_url = models.CharField(max_length=200, blank=True)
    before_credit = models.JSONField(default=dict, blank=True)
    after_credit = models.JSONField(default=dict, blank=True)
    before_at = models.DateTimeField(null=True, blank=True)
    after_at = models.DateTimeField(null=True, blank=True)
    gps_lat = models.FloatField(null=True, blank=True)
    gps_lng = models.FloatField(null=True, blank=True)
    distance_from_complaint_m = models.FloatField(null=True, blank=True)
    location_ok = models.BooleanField(default=False)
    time_order_ok = models.BooleanField(default=False)
    exif_present = models.BooleanField(default=False)
    notes = models.TextField(blank=True)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.PENDING, db_index=True)
    reviewer = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="reviews")
    reviewer_name = models.CharField(max_length=120, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_comment = models.TextField(blank=True)

    class Meta:
        ordering = ["-after_at"]
        verbose_name_plural = "evidence"

    def __str__(self):
        return f"{self.code} for {self.complaint.code}"
