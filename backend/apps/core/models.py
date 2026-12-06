from django.conf import settings
from django.db import models


class Department(models.Model):
    """A municipal department that owns a set of complaint categories (e.g. Roads & Buildings)."""

    code = models.SlugField(max_length=30, primary_key=True)  # 'roads', 'drainage', ...
    name = models.CharField(max_length=80)
    head_name = models.CharField(max_length=80, blank=True)
    head_user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="headed_departments",
        help_text="Receives level-2 escalations. If empty, the department's reviewers do.",
    )

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Category(models.Model):
    """A complaint type. Severity and SLA feed the priority engine and due dates."""

    code = models.SlugField(max_length=30, primary_key=True)  # 'pothole', 'open_manhole', ...
    name = models.CharField(max_length=80)
    department = models.ForeignKey(Department, on_delete=models.PROTECT, related_name="categories")
    severity = models.FloatField(help_text="0 to 1. Used by the priority score.")
    sla_hours = models.PositiveIntegerField(help_text="Hours allowed before a complaint becomes overdue.")
    is_safety = models.BooleanField(default=False, help_text="Raises a safety alert as soon as it is reported.")
    color = models.CharField(max_length=7, default="#888888")
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "categories"

    def __str__(self):
        return self.name


class SystemConfig(models.Model):
    """Tunable settings (priority weights, DBSCAN, duplicate and recurrence thresholds) kept as JSON."""

    key = models.CharField(max_length=50, unique=True, default="default")
    data = models.JSONField(default=dict)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        verbose_name = "system configuration"

    def __str__(self):
        return f"Config: {self.key}"

    @classmethod
    def current(cls):
        obj, _ = cls.objects.get_or_create(key="default")
        return obj.data


class AuditLog(models.Model):
    """Append-only record of who changed what. Rows are never edited or deleted by the app.

    Phase P7: each row carries the hash of the previous one (see audit_chain.py), so any change is detectable."""

    code = models.CharField(max_length=20, unique=True, null=True, blank=True)  # 'AU-0139' for seeded rows
    at = models.DateTimeField(db_index=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="audit_entries"
    )
    actor_name = models.CharField(max_length=120)
    role = models.CharField(max_length=20, blank=True)
    action = models.CharField(max_length=80, db_index=True)
    entity = models.CharField(max_length=40)
    entity_id = models.CharField(max_length=40, db_index=True)
    details = models.TextField(blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    prev_hash = models.CharField(max_length=64, blank=True, default="")
    hash = models.CharField(max_length=64, blank=True, default="", db_index=True)

    class Meta:
        ordering = ["-at"]

    def save(self, *args, **kwargs):
        if self._state.adding and not self.hash:
            from django.db import transaction

            from .audit_chain import link

            with transaction.atomic():  # the chain lock is held until this row is stored
                link(self)
                return super().save(*args, **kwargs)
        if not self._state.adding:
            raise ValueError("Audit log rows cannot be changed.")
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.at:%Y-%m-%d %H:%M} {self.actor_name}: {self.action} {self.entity_id}"
