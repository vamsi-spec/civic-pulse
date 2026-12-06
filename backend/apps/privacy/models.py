from datetime import timedelta

from django.conf import settings
from django.db import models


class PrivacyRequest(models.Model):
    """A request from a person about their personal data (DPDP Act 2023, sections 11–14). Answer within 90 days."""

    class Kind(models.TextChoices):
        ACCESS = "access", "A summary of my data"
        CORRECTION = "correction", "Correct my data"
        ERASURE = "erasure", "Erase my data"
        GRIEVANCE = "grievance", "Complaint about how my data is handled"
        NOMINATION = "nomination", "Nominate someone to act for me"

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        DONE = "done", "Done"
        REFUSED = "refused", "Refused (with reasons)"

    RESPONSE_DAYS = 90  # DPDP Rules 2025: grievances answered within 90 days

    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                             related_name="privacy_requests")
    kind = models.CharField(max_length=20, choices=Kind.choices)
    details = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN, db_index=True)
    created_at = models.DateTimeField()
    due_at = models.DateTimeField()
    resolved_at = models.DateTimeField(null=True, blank=True)
    response = models.TextField(blank=True)
    handled_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if not self.due_at and self.created_at:
            self.due_at = self.created_at + timedelta(days=self.RESPONSE_DAYS)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.kind} ({self.status})"
