from django.db import migrations, models


class Migration(migrations.Migration):
    """Auth plan A6: breached-password check date, unused-account warning, emergency (break-glass) account."""

    dependencies = [("accounts", "0007_second_factors")]

    operations = [
        migrations.AddField("user", "password_checked_at", models.DateTimeField(
            blank=True, null=True, help_text="Last breached-password check.")),
        migrations.AddField("user", "dormant_warned_at", models.DateTimeField(blank=True, null=True)),
        migrations.AddField("user", "is_break_glass", models.BooleanField(
            default=False, help_text="Sealed emergency administrator account.")),
    ]
