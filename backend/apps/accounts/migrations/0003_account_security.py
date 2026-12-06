import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("accounts", "0002_user_department_user_staff_code_user_wards")]

    operations = [
        migrations.AddField("user", "must_change_password", models.BooleanField(
            default=False, help_text="Ask for a new password at the next sign-in.")),
        migrations.AddField("user", "totp_secret", models.CharField(blank=True, max_length=64)),
        migrations.AddField("user", "totp_enabled", models.BooleanField(default=False)),
        migrations.AddField("user", "failed_logins", models.PositiveSmallIntegerField(default=0)),
        migrations.AddField("user", "locked_until", models.DateTimeField(blank=True, null=True)),
        migrations.AddField("user", "tokens_valid_after", models.DateTimeField(
            blank=True, null=True, help_text="Sign-in tokens issued before this are refused (sign out everywhere).")),
        migrations.AddField("user", "phone_verified", models.BooleanField(default=False)),
        migrations.AddField("user", "language", models.CharField(
            choices=[("en", "English"), ("te", "Telugu")], default="en", max_length=5)),
        migrations.CreateModel(
            name="OneTimeCode",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("purpose", models.CharField(choices=[("sms_login", "SMS sign-in code"), ("setup", "Account setup link"),
                                                      ("reset", "Password reset link")], db_index=True, max_length=20)),
                ("phone", models.CharField(blank=True, db_index=True, max_length=15)),
                ("secret_hash", models.CharField(db_index=True, max_length=64)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("expires_at", models.DateTimeField()),
                ("attempts", models.PositiveSmallIntegerField(default=0)),
                ("used_at", models.DateTimeField(blank=True, null=True)),
                ("ip", models.GenericIPAddressField(blank=True, null=True)),
                ("user", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE,
                                           related_name="one_time_codes", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-created_at"],
                     "indexes": [models.Index(fields=["purpose", "phone", "created_at"], name="accounts_on_purpose_8f1c2e_idx")]},
        ),
    ]
