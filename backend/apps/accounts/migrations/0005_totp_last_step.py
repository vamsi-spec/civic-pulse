from django.db import migrations, models


class Migration(migrations.Migration):
    """Auth plan A1: remember the last accepted authenticator step, so a code cannot be used twice."""

    dependencies = [("accounts", "0004_privacy_consent")]

    operations = [
        migrations.AddField(
            model_name="user",
            name="totp_last_step",
            field=models.BigIntegerField(default=0, help_text="Last 30-second step whose code was accepted (no reuse)."),
        ),
    ]
