from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("ingestion", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="importbatch",
            name="committed_at",
            field=models.DateTimeField(blank=True, help_text="When the valid rows became complaints", null=True),
        ),
    ]
