import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

STATUSES = [("Open", "Open"), ("Assigned", "Assigned"), ("In Progress", "In Progress"), ("On Hold", "On Hold"),
            ("Resolved", "Resolved"), ("Closed", "Closed"), ("Reopened", "Reopened"), ("Merged", "Merged")]


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("complaints", "0003_evidence_review_comment"),
    ]

    operations = [
        migrations.AlterField(
            model_name="complaint", name="status",
            field=models.CharField(choices=STATUSES, db_index=True, default="Open", max_length=20),
        ),
        migrations.AddField(model_name="complaint", name="escalation_level",
                            field=models.PositiveSmallIntegerField(default=0, db_index=True)),
        migrations.AddField(model_name="complaint", name="escalated_at",
                            field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name="complaint", name="on_hold_since",
                            field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name="complaint", name="paused_hours", field=models.FloatField(default=0)),
        migrations.AddField(model_name="complaint", name="citizen_rating",
                            field=models.PositiveSmallIntegerField(blank=True, null=True)),
        migrations.AddField(model_name="complaint", name="citizen_feedback",
                            field=models.CharField(blank=True, max_length=500)),
        migrations.AddField(model_name="complaint", name="rated_at",
                            field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name="complaint", name="reopen_count",
                            field=models.PositiveSmallIntegerField(default=0)),
        migrations.CreateModel(
            name="ComplaintNote",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("author_name", models.CharField(max_length=120)),
                ("author_role", models.CharField(blank=True, max_length=20)),
                ("text", models.TextField()),
                ("internal", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField()),
                ("author", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                                             related_name="+", to=settings.AUTH_USER_MODEL)),
                ("complaint", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="notes",
                                                to="complaints.complaint")),
            ],
            options={"ordering": ["complaint", "created_at", "id"]},
        ),
    ]
