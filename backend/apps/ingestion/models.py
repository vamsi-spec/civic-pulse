from django.conf import settings
from django.db import models


class ImportBatch(models.Model):
    """One uploaded CSV of complaints and its data-quality summary."""

    code = models.CharField(max_length=20, unique=True)  # 'IB-007'
    file_name = models.CharField(max_length=200)
    file = models.FileField(upload_to="imports/", null=True, blank=True)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    uploaded_by_name = models.CharField(max_length=120, blank=True)
    at = models.DateTimeField()
    rows = models.PositiveIntegerField(default=0)
    valid = models.PositiveIntegerField(default=0)
    issues = models.JSONField(default=dict, blank=True, help_text="Counts per problem type")
    synthetic = models.BooleanField(default=False)
    committed_at = models.DateTimeField(null=True, blank=True, help_text="When the valid rows became complaints")

    class Meta:
        ordering = ["-at"]
        verbose_name_plural = "import batches"

    def __str__(self):
        return f"{self.code} {self.file_name}"


class ImportRow(models.Model):
    """A single CSV row: its raw values, any validation errors, and the complaint it created."""

    batch = models.ForeignKey(ImportBatch, on_delete=models.CASCADE, related_name="row_set")
    row_number = models.PositiveIntegerField()
    data = models.JSONField(default=dict)
    errors = models.JSONField(default=list, blank=True)
    complaint = models.ForeignKey("complaints.Complaint", null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        ordering = ["batch", "row_number"]

    def __str__(self):
        return f"{self.batch.code} row {self.row_number}"
