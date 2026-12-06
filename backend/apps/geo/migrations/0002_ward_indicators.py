from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("geo", "0001_initial"),
    ]

    operations = [
        migrations.AddField(model_name="ward", name="drainage_coverage_pct",
                            field=models.FloatField(blank=True, null=True)),
        migrations.AddField(model_name="ward", name="road_density_km_per_km2",
                            field=models.FloatField(blank=True, null=True)),
        migrations.AddField(model_name="ward", name="indicator_source",
                            field=models.CharField(blank=True, max_length=120)),
        migrations.AddField(model_name="ward", name="indicator_date",
                            field=models.CharField(blank=True, max_length=20)),
        migrations.AddField(model_name="ward", name="indicator_missingness",
                            field=models.CharField(blank=True, max_length=120)),
    ]
