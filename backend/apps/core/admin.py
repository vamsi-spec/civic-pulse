from django.contrib import admin

from .models import AuditLog, Category, Department, SystemConfig


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ["code", "name", "head_name"]
    search_fields = ["code", "name", "head_name"]


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ["code", "name", "department", "severity", "sla_hours", "is_safety", "is_active"]
    list_filter = ["department", "is_safety", "is_active"]
    search_fields = ["code", "name"]


@admin.register(SystemConfig)
class SystemConfigAdmin(admin.ModelAdmin):
    list_display = ["key", "updated_at", "updated_by"]


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ["at", "actor_name", "role", "action", "entity", "entity_id"]
    list_filter = ["role", "action", "entity"]
    search_fields = ["actor_name", "entity_id", "details"]
    date_hierarchy = "at"

    # append-only: viewable, not editable
    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
