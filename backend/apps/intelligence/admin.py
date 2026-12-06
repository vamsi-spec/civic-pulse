from django.contrib import admin

from .models import Alert, DuplicateCandidate, Hotspot, HotspotRun, RecurrenceLink


@admin.register(Alert)
class AlertAdmin(admin.ModelAdmin):
    list_display = ["code", "type", "complaint", "status", "created_at", "reason"]
    list_filter = ["type", "status"]
    search_fields = ["code", "complaint__code", "reason"]
    raw_id_fields = ["complaint", "handled_by"]


@admin.register(DuplicateCandidate)
class DuplicateCandidateAdmin(admin.ModelAdmin):
    list_display = ["code", "complaint_a", "complaint_b", "distance_m", "time_gap_hours", "score", "status"]
    list_filter = ["status", "ground_truth"]
    search_fields = ["code", "complaint_a__code", "complaint_b__code"]
    raw_id_fields = ["complaint_a", "complaint_b", "reviewed_by"]


@admin.register(RecurrenceLink)
class RecurrenceLinkAdmin(admin.ModelAdmin):
    list_display = ["code", "earlier", "later", "distance_m", "gap_days", "window", "review_status"]
    list_filter = ["window", "review_status"]
    search_fields = ["code", "earlier__code", "later__code"]
    raw_id_fields = ["earlier", "later", "reviewed_by"]


class HotspotInline(admin.TabularInline):
    model = Hotspot
    extra = 0
    fields = ["code", "ward", "count", "open_count", "overdue_count", "dominant_category", "radius_m"]
    readonly_fields = fields
    show_change_link = True


@admin.register(HotspotRun)
class HotspotRunAdmin(admin.ModelAdmin):
    list_display = ["id", "created_at", "method", "eps_m", "min_samples", "is_current"]
    inlines = [HotspotInline]


@admin.register(Hotspot)
class HotspotAdmin(admin.ModelAdmin):
    list_display = ["code", "run", "ward", "count", "open_count", "overdue_count", "dominant_category"]
    list_filter = ["run", "ward", "dominant_category"]
    raw_id_fields = ["members"]
