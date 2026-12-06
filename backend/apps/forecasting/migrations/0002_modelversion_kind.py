from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("forecasting", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="modelversion",
            name="kind",
            field=models.CharField(
                choices=[("forecast", "Ward forecast"), ("classifier", "Category classifier"),
                         ("sla_risk", "Deadline risk")],
                db_index=True, default="forecast", max_length=20,
            ),
        ),
    ]
