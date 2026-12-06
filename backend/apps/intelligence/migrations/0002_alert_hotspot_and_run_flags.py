import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("intelligence", "0001_initial"),
        ("geo", "0001_initial"),
        ("core", "0001_initial"),
        ("complaints", "0002_complaint_is_escalated"),
    ]

    operations = [
        migrations.AlterField(
            model_name="alert",
            name="complaint",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE,
                                    related_name="alerts", to="complaints.complaint"),
        ),
        migrations.AddField(
            model_name="alert",
            name="hotspot_code",
            field=models.CharField(blank=True, max_length=20),
        ),
        migrations.AddField(
            model_name="alert",
            name="ward",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                                    related_name="+", to="geo.ward"),
        ),
        migrations.AddField(
            model_name="alert",
            name="category",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                                    related_name="+", to="core.category"),
        ),
        migrations.AddField(
            model_name="hotspotrun",
            name="window_days",
            field=models.PositiveIntegerField(default=180),
        ),
        migrations.AddField(
            model_name="hotspotrun",
            name="is_ground_truth",
            field=models.BooleanField(default=False, help_text="Planted hotspots from the synthetic data"),
        ),
    ]
