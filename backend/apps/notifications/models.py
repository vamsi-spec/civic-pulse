from django.conf import settings
from django.db import models


class Notification(models.Model):
    """One message for one user: a status change, an escalation, a note, a monthly report."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    kind = models.CharField(max_length=30)  # status, escalation, transfer, note, merged, rating, reopen, report, new
    title = models.CharField(max_length=120)
    body = models.CharField(max_length=500, blank=True)
    complaint = models.ForeignKey("complaints.Complaint", null=True, blank=True, on_delete=models.SET_NULL,
                                  related_name="+")
    link = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(db_index=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["user", "read_at"], name="notif_user_read_idx")]

    def __str__(self):
        return f"{self.user_id}: {self.title}"


class Message(models.Model):
    """Outbox: one SMS or email to one recipient. The worker sends it and retries failures with back-off."""

    class Channel(models.TextChoices):
        SMS = "sms", "SMS"
        EMAIL = "email", "Email"

    class Status(models.TextChoices):
        QUEUED = "queued", "Queued"
        SENT = "sent", "Sent"
        FAILED = "failed", "Failed"

    channel = models.CharField(max_length=10, choices=Channel.choices)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                             related_name="messages")
    to = models.CharField(max_length=254)
    template = models.CharField(max_length=40)
    language = models.CharField(max_length=5, default="en")
    subject = models.CharField(max_length=200, blank=True)
    body = models.TextField()
    variables = models.JSONField(default=list, blank=True)  # SMS template values in order (VAR1, VAR2, …)
    complaint = models.ForeignKey("complaints.Complaint", null=True, blank=True, on_delete=models.SET_NULL,
                                  related_name="+")
    event_key = models.CharField(max_length=120, unique=True)  # one message per recipient per event and channel
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.QUEUED, db_index=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    next_attempt_at = models.DateTimeField(db_index=True)
    last_error = models.CharField(max_length=300, blank=True)
    provider_ref = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(db_index=True)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.channel} {self.template} → {self.to} ({self.status})"


class Preference(models.Model):
    """What a person wants besides the in-app bell. Absent row = everything on."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notify_prefs")
    sms = models.BooleanField(default=True)
    email = models.BooleanField(default=True)
    daily_digest = models.BooleanField(default=True)

    def __str__(self):
        return f"prefs of {self.user_id}"
