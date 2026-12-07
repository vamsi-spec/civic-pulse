"""
Personal data duties (DPDP Act 2023 and DPDP Rules 2025; production phase P7).

    consent        a citizen accepts the current privacy notice before using the service (Act s.6)
    export_for     "download my data": everything held about the person, as one JSON document (s.11)
    erase_account  "delete my account": the person is removed; complaints stay, without the person (s.12)
    retention_job  personal details are removed when they are no longer needed (s.8(7)), nightly

What stays after erasure, and why: the complaint itself (place, issue, photos, work done) is a municipal record that
other residents and the audit trail depend on. It no longer says who reported it.
"""

import logging
from datetime import timedelta

from django.conf import settings
from django.db import transaction

from apps.core import clock
from apps.core.audit import record

log = logging.getLogger("civicpulse.privacy")
ANON = "Citizen (details removed)"


def privacy_required(user):
    """True while a citizen has not accepted the current version of the privacy notice."""
    return getattr(user, "role", None) == "citizen" and user.privacy_version != settings.PRIVACY_NOTICE_VERSION


def accept(request, user, version):
    if version != settings.PRIVACY_NOTICE_VERSION:
        return False
    user.privacy_version, user.privacy_accepted_at = version, clock.now()
    user.save(update_fields=["privacy_version", "privacy_accepted_at"])
    record(request, "Privacy notice accepted", "User", str(user.pk), f"Version {version}")
    return True


# ---------------------------------------------------------------- remove a person from complaints
def anonymise_complaint(c, now=None):
    """Remove the reporter from one complaint: name, phone, account link, their name in the timeline and notes."""
    from apps.complaints.models import ComplaintNote, StatusEvent

    if c.personal_data_removed_at:
        return False
    old = c.citizen_name
    citizen_id = c.citizen_id
    if old:
        StatusEvent.objects.filter(complaint=c, by_name=old).update(by_name=ANON, by=None)
    if citizen_id:
        ComplaintNote.objects.filter(complaint=c, author_id=citizen_id).update(author_name=ANON, author=None)
    c.citizen, c.citizen_name, c.citizen_phone = None, ANON, ""
    c.personal_data_removed_at = now or clock.now()
    c.save(update_fields=["citizen", "citizen_name", "citizen_phone", "personal_data_removed_at", "updated_at"])
    return True


# ---------------------------------------------------------------- download my data
def export_for(user, request=None):
    from apps.complaints.models import Complaint, ComplaintNote
    from apps.complaints.representation import complaint_dict, iso
    from apps.notifications.models import Message, Notification, Preference

    complaints = list(Complaint.objects.filter(citizen=user).select_related(
        "category", "ward", "officer", "assigned_to", "group", "duplicate_of", "recurrence_of")
        .prefetch_related("history"))
    notes = ComplaintNote.objects.filter(complaint__in=complaints, internal=False).select_related("complaint")
    pref = Preference.objects.filter(user=user).first()
    return {
        "about": "Everything CivicPulse (GVMC) holds about you, as of the time below. Internal staff notes are "
                 "not included; ask the grievance officer if you need them.",
        "exportedAt": iso(clock.now()),
        "profile": {"name": user.full_name, "phone": user.phone, "language": user.language, "role": user.role,
                    "accountCreated": iso(user.date_joined), "lastSignIn": iso(user.last_login),
                    "privacyNotice": {"version": user.privacy_version, "acceptedAt": iso(user.privacy_accepted_at)}},
        "registration": _registration(user),
        "preferences": {"sms": pref.sms if pref else True, "email": pref.email if pref else True},
        "complaints": [complaint_dict(c, user=user, request=request, with_history=True) for c in complaints],
        "messagesOnYourComplaints": [
            {"complaint": n.complaint.code, "from": n.author_name, "text": n.text, "at": iso(n.created_at)}
            for n in notes],
        "notifications": [{"title": n.title, "body": n.body, "at": iso(n.created_at), "read": bool(n.read_at)}
                          for n in Notification.objects.filter(user=user)],
        "textMessagesAndEmails": [{"channel": m.channel, "to": m.to, "text": m.body, "status": m.status,
                                   "at": iso(m.created_at)} for m in Message.objects.filter(user=user)],
        "privacyRequests": [{"kind": r.kind, "details": r.details, "status": r.status, "at": iso(r.created_at),
                             "response": r.response} for r in user.privacy_requests.all()],
    }


def _registration(user):
    from apps.accounts.models import CitizenProfile

    p = CitizenProfile.objects.filter(user=user).select_related("ward").first()
    if p is None:
        return None
    return {"gender": p.get_gender_display(), "address": p.address, "locality": p.locality, "pincode": p.pincode,
            "ward": p.ward.name if p.ward else None, "email": p.email, "emailConfirmed": bool(p.email_verified_at),
            "aadhaarVerified": bool(p.aadhaar_verified_at), "aadhaarLast4": p.aadhaar_last4 or None}


# ---------------------------------------------------------------- delete my account
def erase_account(request, user):
    """Erase a citizen: the account is closed and every trace of the person is removed from their complaints."""
    from apps.accounts.models import OneTimeCode
    from apps.accounts.security import mask_phone
    from apps.complaints.models import Complaint
    from apps.core.datacache import bulk_changes
    from apps.notifications.models import Message, Notification, Preference

    now = clock.now()
    phone = user.phone
    with transaction.atomic(), bulk_changes():
        complaints = list(Complaint.objects.filter(citizen=user))
        for c in complaints:
            anonymise_complaint(c, now)
        Notification.objects.filter(user=user).delete()
        Preference.objects.filter(user=user).delete()
        from apps.accounts.models import CitizenProfile

        CitizenProfile.objects.filter(user=user).delete()  # registration details: address, email, Aadhaar check
        Message.objects.filter(user=user).update(to=mask_phone(phone) if phone else "(erased)", user=None)
        if phone:
            OneTimeCode.objects.filter(phone=phone).delete()
        user.full_name, user.phone, user.email = "", "", f"erased-{user.pk}@erased.invalid"
        user.is_active, user.phone_verified = False, False
        user.privacy_version, user.privacy_accepted_at = "", None
        user.tokens_valid_after = now
        user.set_unusable_password()
        user.save()
        record(request, "Account erased at the person's request", "User", str(user.pk),
               f"{len(complaints)} complaint(s) kept without personal details")
    return {"complaintsKept": len(complaints)}


# ---------------------------------------------------------------- retention (nightly)
def retention_job(now=None):
    """Remove personal details that are no longer needed (DPDP Act s.8(7)). Periods are set in settings."""
    from apps.accounts.models import OneTimeCode
    from apps.complaints.models import Complaint
    from apps.core.datacache import bulk_changes
    from apps.notifications.models import Message, Notification

    now = now or clock.now()
    cutoff = now - timedelta(days=settings.PRIVACY_RETENTION_DAYS)
    done = Complaint.objects.filter(personal_data_removed_at__isnull=True).exclude(citizen_name=ANON)
    finished = (done.filter(status="Closed", closed_at__lt=cutoff)
                | done.filter(status="Merged", updated_at__lt=cutoff))
    anonymised = 0
    with bulk_changes():
        for c in finished.iterator(chunk_size=500):
            anonymised += anonymise_complaint(c, now)
    messages = Message.objects.filter(created_at__lt=now - timedelta(days=settings.MESSAGE_RETENTION_DAYS)).delete()[0]
    notes = Notification.objects.filter(read_at__isnull=False,
                                        created_at__lt=now - timedelta(days=settings.NOTIFICATION_RETENTION_DAYS)
                                        ).delete()[0]
    codes = OneTimeCode.objects.filter(created_at__lt=now - timedelta(days=30)).delete()[0]
    result = {"complaintsAnonymised": anonymised, "messagesDeleted": messages, "notificationsDeleted": notes,
              "signInCodesDeleted": codes}
    log.info("retention: %s", result)
    return result
