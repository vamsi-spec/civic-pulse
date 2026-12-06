"""notify(): the one way every app sends a user a message – the in-app bell, plus SMS and email (phase P4)."""

import logging

from apps.core import clock

from .models import Notification

log = logging.getLogger("civicpulse.notifications")


def notify(users, kind, title, body="", complaint=None, link="", sms=None):
    """
    Send one in-app notification to each distinct, active user, and queue their SMS or email.

    sms = (template, {extra values}) for citizens, e.g. ("resolved", {}); see templates.SMS.
    Never raises: a failed notice must not undo the work that caused it.
    """
    try:
        seen, rows, people, now = set(), [], [], clock.now()
        for u in users or []:
            if u is None or not u.is_active or u.pk in seen:
                continue
            seen.add(u.pk)
            people.append(u)
            rows.append(Notification(user=u, kind=kind, title=title[:120], body=body[:500], complaint=complaint,
                                     link=link[:200], created_at=now))
        created = Notification.objects.bulk_create(rows)
    except Exception:
        log.exception("could not store notifications (%s)", kind)
        return 0
    try:
        from .outbox import fan_out

        fan_out(created, people, kind, sms)
    except Exception:
        log.exception("could not queue SMS/email (%s)", kind)
    return len(created)
