"""
Messages to a user about their own account (auth plan A3/A5): locked, new device, password or second step changed,
recovery code used. Staff get an email through the outbox (retried, logged); citizens, whose accounts have no real
email, get an SMS where a DLT template exists. Never raises: a failed message must not undo the security action.
"""

import logging
import time

log = logging.getLogger("civicpulse.security")

FOOTER = ("\n\nIf this was not you, reset your password now and tell your administrator."
          "\n\n— CivicPulse, Greater Visakhapatnam Municipal Corporation")


def email_user(user, template, subject, body):
    try:
        from apps.notifications.outbox import queue_email, real_email

        if not real_email(user.email):
            return False
        queue_email(to=user.email, subject=subject, body=body + FOOTER, template=template, user=user,
                    event_key=f"acct:{template}:{user.pk}:{time.time_ns()}")
        return True
    except Exception as exc:
        log.warning("account email %s not queued for user %s: %s", template, user.pk, exc)
        return False


def tell_admins(title, body):
    try:
        from apps.notifications.services import notify

        from apps.accounts.models import User

        notify(User.objects.filter(role=User.Role.ADMIN, is_active=True), "security", title, body)
    except Exception as exc:
        log.warning("admin notification not sent: %s", exc)
