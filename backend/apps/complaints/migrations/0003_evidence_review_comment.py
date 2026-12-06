from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("complaints", "0002_complaint_is_escalated"),
    ]

    operations = [
        migrations.AddField(
            model_name="evidence",
            name="review_comment",
            field=models.TextField(blank=True),
        ),
    ]
