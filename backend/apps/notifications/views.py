from django.db.models import Count
from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsAdmin
from apps.complaints.representation import iso
from apps.core import clock
from apps.core.audit import record

from .channels import mask
from .models import Message, Notification, Preference
from .outbox import retry


def item(n):
    return {"id": n.id, "kind": n.kind, "title": n.title, "body": n.body, "link": n.link or None,
            "complaint": n.complaint.code if n.complaint_id else None, "at": iso(n.created_at),
            "read": n.read_at is not None}


@extend_schema(tags=["notifications"])
class NotificationList(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(summary="My notifications: unread count and the latest ones (?limit=, ?unread=1)",
                   responses=OpenApiTypes.OBJECT)
    def get(self, request):
        qs = Notification.objects.filter(user=request.user).select_related("complaint")
        unread = qs.filter(read_at__isnull=True)
        try:
            limit = max(1, min(int(request.query_params.get("limit", 20)), 100))
        except ValueError:
            limit = 20
        items = (unread if request.query_params.get("unread") == "1" else qs)[:limit]
        return Response({"unread": unread.count(), "items": [item(n) for n in items]})


@extend_schema(tags=["notifications"])
class NotificationRead(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Mark notifications read: {ids: [..]} or {all: true}", request=OpenApiTypes.OBJECT,
                   responses=OpenApiTypes.OBJECT)
    def post(self, request):
        qs = Notification.objects.filter(user=request.user, read_at__isnull=True)
        if not request.data.get("all"):
            ids = [i for i in (request.data.get("ids") or []) if str(i).isdigit()]
            qs = qs.filter(id__in=ids)
        marked = qs.update(read_at=clock.now())
        left = Notification.objects.filter(user=request.user, read_at__isnull=True).count()
        return Response({"marked": marked, "unread": left})


# ---------------------------------------------------------------- phase P4: preferences and the outbox
@extend_schema(tags=["notifications"])
class PreferenceView(APIView):
    permission_classes = [IsAuthenticated]

    @staticmethod
    def as_json(p):
        return {"sms": p.sms, "email": p.email, "dailyDigest": p.daily_digest}

    @extend_schema(summary="My SMS / email preferences", responses=OpenApiTypes.OBJECT)
    def get(self, request):
        p = Preference.objects.filter(user=request.user).first() or Preference(user=request.user)
        return Response(self.as_json(p))

    @extend_schema(summary="Change my SMS / email preferences", request=OpenApiTypes.OBJECT,
                   responses=OpenApiTypes.OBJECT)
    def put(self, request):
        p, _ = Preference.objects.get_or_create(user=request.user)
        for key, field in (("sms", "sms"), ("email", "email"), ("dailyDigest", "daily_digest")):
            if key in request.data:
                setattr(p, field, bool(request.data[key]))
        p.save()
        record(request, "Notification preferences changed", "User", request.user.email,
               ", ".join(f"{k} {'on' if v else 'off'}" for k, v in self.as_json(p).items()))
        return Response(self.as_json(p))


def message_json(m):
    return {"id": m.id, "channel": m.channel, "to": mask(m.to) if m.channel == "sms" else m.to,
            "template": m.template, "language": m.language, "subject": m.subject or None, "body": m.body,
            "complaint": m.complaint.code if m.complaint_id else None, "status": m.status, "attempts": m.attempts,
            "nextAttemptAt": iso(m.next_attempt_at) if m.status == "queued" else None, "error": m.last_error or None,
            "providerRef": m.provider_ref or None, "createdAt": iso(m.created_at), "sentAt": iso(m.sent_at)}


@extend_schema(tags=["notifications"])
class OutboxList(APIView):
    permission_classes = [IsAdmin]

    @extend_schema(summary="Outbox log (admin): ?status=queued|sent|failed, ?channel=sms|email, ?complaint=",
                   responses=OpenApiTypes.OBJECT)
    def get(self, request):
        q = request.query_params
        qs = Message.objects.select_related("complaint")
        if q.get("status"):
            qs = qs.filter(status=q["status"])
        if q.get("channel"):
            qs = qs.filter(channel=q["channel"])
        if q.get("complaint"):
            qs = qs.filter(complaint__code__iexact=q["complaint"].strip())
        counts = dict(Message.objects.values_list("status").annotate(n=Count("id")).values_list("status", "n"))
        return Response({"counts": {s: counts.get(s, 0) for s in Message.Status.values},
                         "items": [message_json(m) for m in qs[:300]]})


@extend_schema(tags=["notifications"])
class OutboxRetry(APIView):
    permission_classes = [IsAdmin]

    @extend_schema(summary="Send a failed message again (admin)", request=None, responses=OpenApiTypes.OBJECT)
    def post(self, request, pk):
        m = Message.objects.filter(pk=pk).first()
        if m is None:
            return Response({"detail": "Message not found."}, status=404)
        if m.status != Message.Status.FAILED:
            return Response({"detail": "Only failed messages can be retried."}, status=400)
        retry(m)
        record(request, "Message retried", "Message", str(m.id), f"{m.channel} {m.template} to {message_json(m)['to']}")
        return Response(message_json(m))
