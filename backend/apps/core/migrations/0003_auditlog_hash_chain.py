from django.db import migrations, models


def backfill(apps, schema_editor):
    """Chain the rows that already exist, oldest first (the log is append-only, so this happens once)."""
    from apps.core.audit_chain import digest

    AuditLog = apps.get_model("core", "AuditLog")
    prev = ""
    batch = []
    for row in AuditLog.objects.order_by("id").iterator(chunk_size=2000):
        row.prev_hash = prev
        row.hash = digest(prev, row)
        prev = row.hash
        batch.append(row)
        if len(batch) >= 2000:
            AuditLog.objects.bulk_update(batch, ["prev_hash", "hash"])
            batch = []
    if batch:
        AuditLog.objects.bulk_update(batch, ["prev_hash", "hash"])


class Migration(migrations.Migration):
    dependencies = [("core", "0002_department_head_user")]

    operations = [
        migrations.AddField(model_name="auditlog", name="prev_hash",
                            field=models.CharField(blank=True, default="", max_length=64)),
        migrations.AddField(model_name="auditlog", name="hash",
                            field=models.CharField(blank=True, db_index=True, default="", max_length=64)),
        migrations.RunPython(backfill, migrations.RunPython.noop),
    ]
