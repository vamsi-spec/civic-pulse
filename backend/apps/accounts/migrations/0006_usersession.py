import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    """Auth plan A2: server-side browser sessions (the cookie holds a random key; the database only its hash)."""

    dependencies = [("accounts", "0005_totp_last_step")]

    operations = [
        migrations.CreateModel(
            name="UserSession",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("key_hash", models.CharField(max_length=64, unique=True)),
                ("role_at_issue", models.CharField(max_length=20)),
                ("auth_level", models.CharField(choices=[("password", "Password"), ("two_step", "Password + second step"),
                                                         ("sms", "SMS code")], max_length=10)),
                ("created_at", models.DateTimeField(db_index=True)),
                ("last_seen_at", models.DateTimeField()),
                ("reauth_at", models.DateTimeField(help_text="Last time the user proved who they are (sign-in or step-up).")),
                ("idle_expires_at", models.DateTimeField()),
                ("absolute_expires_at", models.DateTimeField()),
                ("user_agent", models.CharField(blank=True, max_length=300)),
                ("device", models.CharField(blank=True, max_length=80)),
                ("ip_first", models.GenericIPAddressField(blank=True, null=True)),
                ("ip_last", models.GenericIPAddressField(blank=True, null=True)),
                ("revoked_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("revoked_reason", models.CharField(blank=True, max_length=60)),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="sessions",
                                           to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-last_seen_at"]},
        ),
        migrations.AddIndex(
            model_name="usersession",
            index=models.Index(fields=["user", "revoked_at"], name="accounts_session_user_idx"),
        ),
    ]
