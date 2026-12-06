from django.contrib import admin

from .models import Complaint, Evidence, IssueGroup, StatusEvent


class StatusEventInline(admin.TabularInline):
    model = StatusEvent
    extra = 0
    fields = ["status", "at", "by_name", "note"]
    readonly_fields = fields


class EvidenceInline(admin.TabularInline):
    model = Evidence
    extra = 0
    fields = ["code", "staff_name", "status", "after_at"]
    readonly_fields = fields
    show_change_link = True


@admin.register(Complaint)
class ComplaintAdmin(admin.ModelAdmin):
    list_display = ["code", "category", "ward", "status", "priority", "priority_score", "is_overdue", "created_at"]
    list_filter = ["status", "priority", "department", "category", "is_overdue", "is_safety", "source", "ward"]
    search_fields = ["code", "description", "citizen_name", "address"]
    date_hierarchy = "created_at"
    list_select_related = ["category", "ward"]
    raw_id_fields = ["citizen", "officer", "assigned_to", "group", "duplicate_of", "recurrence_of"]
    inlines = [StatusEventInline, EvidenceInline]


@admin.register(StatusEvent)
class StatusEventAdmin(admin.ModelAdmin):
    list_display = ["complaint", "status", "at", "by_name"]
    list_filter = ["status"]
    search_fields = ["complaint__code", "by_name", "note"]
    raw_id_fields = ["complaint", "by"]


@admin.register(Evidence)
class EvidenceAdmin(admin.ModelAdmin):
    list_display = ["code", "complaint", "staff_name", "status", "location_ok", "time_order_ok", "exif_present"]
    list_filter = ["status", "location_ok", "time_order_ok", "exif_present"]
    search_fields = ["code", "complaint__code", "staff_name", "reviewer_name"]
    raw_id_fields = ["complaint", "staff", "reviewer"]


@admin.register(IssueGroup)
class IssueGroupAdmin(admin.ModelAdmin):
    list_display = ["code", "created_at"]
    search_fields = ["code"]
