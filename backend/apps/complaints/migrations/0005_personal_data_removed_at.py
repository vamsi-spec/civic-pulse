from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("complaints", "0004_workflow_p3")]

    operations = [
        migrations.AddField(model_name="complaint", name="personal_data_removed_at",
                            field=models.DateTimeField(blank=True, null=True,
                                                       help_text="When the reporter's name and phone were removed")),
    ]
