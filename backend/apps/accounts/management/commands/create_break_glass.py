"""
Create (or replace) the sealed emergency administrator account (auth plan A6):

    python manage.py create_break_glass --email emergency@gvmc.example

It prints, ONCE, a long random password, an authenticator key and 10 recovery codes. Print the page, seal it in an
envelope signed across the flap, and give it to the HoD / guide to keep in a safe. Nothing is stored in plain form.
Any sign-in with this account alerts every administrator, and the account is never switched off for being unused.
Run it again to rotate everything after the envelope has been opened.
"""

import secrets

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.accounts import security as sec
from apps.accounts.auth_views import sign_out_everywhere
from apps.accounts.models import User


class Command(BaseCommand):
    help = "Create or rotate the break-glass emergency administrator account"

    def add_arguments(self, parser):
        parser.add_argument("--email", required=True)

    @transaction.atomic
    def handle(self, email, **opts):
        user = User.objects.filter(email__iexact=email).first()
        if user is not None and not user.is_break_glass:
            raise SystemExit(f"{email} is an ordinary account; choose another address for the emergency account.")
        password = secrets.token_urlsafe(24)
        if user is None:
            user = User.objects.create_user(email=email.lower(), password=password, full_name="Emergency administrator",
                                            role=User.Role.ADMIN, staff_code="BREAK")
        else:
            user.set_password(password)
            sign_out_everywhere(user, "break-glass rotated")
        user.is_break_glass, user.is_active, user.must_change_password = True, True, False
        user.totp_secret, user.totp_enabled, user.totp_last_step = sec.new_totp_secret(), True, 0
        user.save()
        codes = sec.new_recovery_codes(user)
        self.stdout.write("\n".join([
            "", "CivicPulse emergency administrator (break-glass) — PRINT, SEAL, DO NOT SAVE THIS ON A COMPUTER",
            f"  Email:              {user.email}",
            f"  Password:           {password}",
            f"  Authenticator key:  {user.totp_secret}   (add to an authenticator app only when needed)",
            "  Recovery codes:     " + "  ".join(codes[:5]),
            "                      " + "  ".join(codes[5:]),
            "  Using this account alerts every administrator. Rotate it after use: run this command again.", ""]))
