"""
Account lifecycle (auth plan A6, gap G14): accounts nobody uses are switched off, administrators review who has
access every month, and the sealed emergency (break-glass) administrator raises an alarm whenever it is used.

* daily()        - staff not signed in for DORMANT_DAYS are deactivated (warned by email DORMANT_WARN_DAYS before);
                   sign-in sessions ended more than SESSION_LOG_DAYS ago, old one-time codes and old approvals are
                   deleted (the audit log keeps the sign-in events).
* access_review() - every staff account with role, department, wards, last sign-in and second steps, for the
                   department heads to sign each month (XLSX); administrators are told when it is ready.
* break_glass_used() - called when the emergency account signs in.
"""

import logging
from datetime import timedelta
from io import BytesIO

from django.conf import settings
from django.utils import timezone

from apps.core import metrics

from . import notices

log = logging.getLogger("civicpulse.security")


def _system_audit(user, action, details):
    from apps.core.models import AuditLog

    from apps.core import clock

    AuditLog.objects.create(at=clock.now(), actor=None, actor_name="CivicPulse (automatic)", role="system",
                            action=action, entity="User", entity_id=user.staff_code or str(user.pk), details=details)


def last_activity(user):
    return user.last_login or user.date_joined


def daily(now=None):
    from .auth_views import sign_out_everywhere
    from .models import AdminApproval, OneTimeCode, User, UserSession

    now = now or timezone.now()
    limit, warn = settings.DORMANT_DAYS, settings.DORMANT_WARN_DAYS
    staff = User.objects.exclude(role=User.Role.CITIZEN).filter(is_active=True, is_break_glass=False)
    deactivated, warned = [], []
    for user in staff:
        idle_days = (now - last_activity(user)).days
        if idle_days >= limit:
            user.is_active = False
            user.save(update_fields=["is_active"])
            sign_out_everywhere(user, "account not used")
            _system_audit(user, "User deactivated", f"{user.full_name}: not signed in for {idle_days} days")
            deactivated.append(user.staff_code or user.email)
            continue
        already_warned = user.dormant_warned_at and user.dormant_warned_at > last_activity(user)
        if idle_days >= limit - warn and not already_warned:
            notices.email_user(user, "dormant_warning", "CivicPulse: your account will be switched off soon",
                               f"You have not signed in to CivicPulse for {idle_days} days. Accounts not used for "
                               f"{limit} days are switched off automatically. Sign in before then to keep it.")
            user.dormant_warned_at = now
            user.save(update_fields=["dormant_warned_at"])
            warned.append(user.staff_code or user.email)
    if deactivated:
        notices.tell_admins("Unused accounts switched off",
                            f"Not signed in for {limit} days: {', '.join(deactivated)}. Reactivate if still needed.")
    old_sessions = UserSession.objects.filter(
        revoked_at__lt=now - timedelta(days=settings.SESSION_LOG_DAYS)).delete()[0]
    old_sessions += UserSession.objects.filter(
        absolute_expires_at__lt=now - timedelta(days=settings.SESSION_LOG_DAYS)).delete()[0]
    old_codes = OneTimeCode.objects.filter(expires_at__lt=now - timedelta(days=30)).delete()[0]
    old_approvals = AdminApproval.objects.filter(expires_at__lt=now - timedelta(days=365)).delete()[0]
    return {"deactivated": len(deactivated), "warned": len(warned), "sessionsDeleted": old_sessions,
            "codesDeleted": old_codes, "approvalsDeleted": old_approvals}


# ---------------------------------------------------------------- monthly access review
COLUMNS = ["Staff code", "Name", "Email", "Role", "Department", "Wards", "Active", "Last sign-in",
           "Days since", "Second steps", "Account created", "Keep? (head signs)"]


def access_review_rows(now=None):
    from .models import User

    now = now or timezone.now()
    rows = []
    qs = User.objects.exclude(role=User.Role.CITIZEN).select_related("department").prefetch_related("wards")
    for u in qs.order_by("role", "staff_code", "email"):
        last = u.last_login
        steps = [s for s, on in (("passkey", u.passkeys.exists()), ("app", u.totp_enabled)) if on]
        role = u.get_role_display() + (" (break-glass)" if u.is_break_glass else "")
        rows.append([u.staff_code, u.full_name, u.email, role,
                     u.department.name if u.department else "", ", ".join(str(w.number) for w in u.wards.all()),
                     "yes" if u.is_active else "no", timezone.localtime(last).strftime("%d %b %Y") if last else "never",
                     (now - last).days if last else "", ", ".join(steps) or "NONE",
                     timezone.localtime(u.date_joined).strftime("%d %b %Y"), ""])
    return rows


def access_review_xlsx(now=None):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    now = now or timezone.now()
    wb = Workbook()
    ws = wb.active
    ws.title = "Access review"
    ws.append([f"CivicPulse access review — {timezone.localtime(now):%B %Y}"])
    ws["A1"].font = Font(bold=True, size=13)
    ws.append(["Each department head confirms that every person below still needs this access, and marks the last "
               "column. Return the signed copy to the system administrator."])
    ws.append([])
    ws.append(COLUMNS)
    for cell in ws[4]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="0F766E")
    warn = PatternFill("solid", fgColor="FDE68A")
    for row in access_review_rows(now):
        ws.append(row)
        if row[9] == "NONE" or (isinstance(row[8], int) and row[8] >= 60) or row[7] == "never":
            for cell in ws[ws.max_row]:
                cell.fill = warn
    for col, width in zip("ABCDEFGHIJKL", (10, 24, 30, 22, 20, 12, 8, 14, 10, 16, 14, 18), strict=True):
        ws.column_dimensions[col].width = width
    ws.freeze_panes = "A5"
    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def monthly_review_ready():
    from .models import User

    staff = User.objects.exclude(role=User.Role.CITIZEN)
    no_step = sum(1 for u in staff.filter(is_active=True) if not (u.totp_enabled or u.passkeys.exists()))
    notices.tell_admins("Monthly access review ready",
                        f"Download it from Users → Access review and send it to the department heads. "
                        f"{staff.filter(is_active=True).count()} active staff accounts, "
                        f"{no_step} without a second step.")
    return {"activeStaff": staff.filter(is_active=True).count(), "withoutSecondStep": no_step}


# ---------------------------------------------------------------- break-glass
def break_glass_used(request, user):
    from apps.core.audit import client_ip

    from .models import User

    metrics.count_event("break_glass_used")
    ip = client_ip(request) or "unknown"
    log.critical("BREAK-GLASS ACCOUNT USED from %s", ip)
    _system_audit(user, "Break-glass account used", f"Signed in from {ip}")
    text = (f"The sealed emergency administrator account ({user.email}) was just used to sign in, from address {ip}. "
            "If this was not a planned emergency, treat it as a security incident: "
            "docs/security/incident-response.md")
    for admin in User.objects.filter(role=User.Role.ADMIN, is_active=True).exclude(pk=user.pk):
        notices.email_user(admin, "break_glass_used", "CivicPulse ALERT: emergency administrator account used", text)
    notices.tell_admins("Emergency administrator account used", text)
