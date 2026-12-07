import re

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def normalise_phones(apps, schema_editor):
    """'+91 98480 12345' and similar -> '+919848012345', so staff can sign in with their mobile number."""
    User = apps.get_model("accounts", "User")
    for user in User.objects.exclude(phone="").only("id", "phone"):
        digits = re.sub(r"\D", "", user.phone)
        if len(digits) == 12 and digits.startswith("91"):
            digits = digits[2:]
        elif len(digits) == 11 and digits.startswith("0"):
            digits = digits[1:]
        if re.fullmatch(r"[6-9]\d{9}", digits) and user.phone != f"+91{digits}":
            User.objects.filter(pk=user.pk).update(phone=f"+91{digits}")


class Migration(migrations.Migration):
    """Government-style sign-in: citizen registration profile, email check codes, one phone number format."""

    dependencies = [("accounts", "0008_lifecycle"), ("geo", "0004_postgis")]

    operations = [
        migrations.CreateModel(
            name="CitizenProfile",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("gender", models.CharField(choices=[("female", "Female"), ("male", "Male"),
                                                     ("transgender", "Transgender"),
                                                     ("not_said", "Prefer not to say")], max_length=12)),
                ("address", models.CharField(max_length=300)),
                ("locality", models.CharField(blank=True, max_length=120)),
                ("pincode", models.CharField(max_length=6)),
                ("email", models.EmailField(blank=True, max_length=254)),
                ("email_verified_at", models.DateTimeField(blank=True, null=True)),
                ("aadhaar_verified_at", models.DateTimeField(blank=True, null=True)),
                ("aadhaar_last4", models.CharField(blank=True, max_length=4)),
                ("aadhaar_name_matches", models.BooleanField(null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("user", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE,
                                              related_name="citizen_profile", to=settings.AUTH_USER_MODEL)),
                ("ward", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                                           related_name="+", to="geo.ward")),
            ],
        ),
        migrations.AlterField(
            model_name="onetimecode",
            name="purpose",
            field=models.CharField(choices=[("sms_login", "SMS sign-in code"), ("setup", "Account setup link"),
                                            ("reset", "Password reset link"),
                                            ("email_verify", "Email address check")],
                                   db_index=True, max_length=20),
        ),
        migrations.RunPython(normalise_phones, migrations.RunPython.noop),
    ]
