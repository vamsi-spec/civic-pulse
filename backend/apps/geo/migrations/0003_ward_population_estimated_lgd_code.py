from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("geo", "0002_ward_indicators")]

    operations = [
        migrations.AddField(
            model_name="ward",
            name="population_estimated",
            field=models.BooleanField(
                default=False, help_text="True when the population is an estimate (no official ward-level count)."),
        ),
        migrations.AddField(
            model_name="ward",
            name="lgd_code",
            field=models.CharField(blank=True, help_text="Local Government Directory ward code", max_length=20),
        ),
    ]
