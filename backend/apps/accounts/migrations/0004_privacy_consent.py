from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("accounts", "0003_account_security")]

    operations = [
        migrations.AddField(model_name="user", name="privacy_version",
                            field=models.CharField(blank=True, max_length=20,
                                                   help_text="Version of the privacy notice the person accepted")),
        migrations.AddField(model_name="user", name="privacy_accepted_at",
                            field=models.DateTimeField(blank=True, null=True)),
    ]
