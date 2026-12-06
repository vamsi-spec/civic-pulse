from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="ModelVersion",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("horizon_days", models.PositiveIntegerField()),
                ("algorithm", models.CharField(max_length=40)),
                ("metrics", models.JSONField(default=dict,
                                             help_text="MAE / RMSE of every model compared for this horizon")),
                ("file_path", models.CharField(blank=True, help_text="Empty when a baseline was the best",
                                               max_length=255)),
                ("is_active", models.BooleanField(default=True)),
            ],
            options={"ordering": ["-created_at", "horizon_days"]},
        ),
        migrations.CreateModel(
            name="ForecastRun",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("data_until", models.DateTimeField(help_text="Complaints up to this moment were used")),
                ("payload", models.JSONField()),
                ("duration_s", models.FloatField(default=0)),
                ("is_current", models.BooleanField(db_index=True, default=True)),
            ],
            options={"ordering": ["-created_at"]},
        ),
    ]
