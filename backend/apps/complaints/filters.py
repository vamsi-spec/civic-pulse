import django_filters as df
from django.db.models import Q

from .models import Complaint


class ComplaintFilter(df.FilterSet):
    """Same filters as the demo's getComplaints(): ward, category, department, status, priority, overdue,
    safety, date range and free-text search."""

    ward = df.NumberFilter(field_name="ward_id")
    category = df.CharFilter(field_name="category_id")
    department = df.CharFilter(field_name="department_id")
    priority = df.CharFilter(field_name="priority")
    status = df.CharFilter(method="filter_status", help_text="'open', 'closed' or an exact status such as 'Resolved'")
    overdue = df.BooleanFilter(field_name="is_overdue")
    safety = df.BooleanFilter(field_name="is_safety")
    assigned_to_me = df.BooleanFilter(method="filter_mine", label="Only jobs assigned to me")
    created_from = df.IsoDateTimeFilter(field_name="created_at", lookup_expr="gte", label="from")
    created_to = df.IsoDateTimeFilter(field_name="created_at", lookup_expr="lte", label="to")
    search = df.CharFilter(method="filter_search", help_text="ID, description, ward, citizen or address")

    class Meta:
        model = Complaint
        fields = []

    def filter_status(self, qs, name, value):
        v = value.strip().lower()
        if v in ("", "all"):
            return qs
        if v == "open":
            return qs.filter(status__in=Complaint.OPEN_STATUSES)
        if v == "closed":
            return qs.exclude(status__in=Complaint.OPEN_STATUSES)
        return qs.filter(status__iexact=value)

    def filter_mine(self, qs, name, value):
        return qs.filter(assigned_to=self.request.user) if value else qs

    def filter_search(self, qs, name, value):
        v = value.strip()
        if not v:
            return qs
        return qs.filter(
            Q(code__icontains=v) | Q(description__icontains=v) | Q(ward__name__icontains=v)
            | Q(citizen_name__icontains=v) | Q(address__icontains=v)
        )

    def __init__(self, data=None, *args, **kwargs):
        # accept ?from= and ?to= like the demo service
        if data is not None and ("from" in data or "to" in data):
            data = data.copy()
            if "from" in data:
                data["created_from"] = data["from"]
            if "to" in data:
                data["created_to"] = data["to"]
        super().__init__(data, *args, **kwargs)
