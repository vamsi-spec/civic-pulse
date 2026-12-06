"""Field names follow the demo JSON files exactly, so the frontend works unchanged."""

from rest_framework import serializers

from apps.complaints.representation import iso

from .models import AuditLog, Category, Department


class DepartmentSerializer(serializers.ModelSerializer):
    id = serializers.CharField(source="code")
    head = serializers.CharField(source="head_name")

    class Meta:
        model = Department
        fields = ["id", "name", "head"]


class CategorySerializer(serializers.ModelSerializer):
    id = serializers.CharField(source="code")
    dept = serializers.CharField(source="department_id")
    slaHours = serializers.IntegerField(source="sla_hours")
    safety = serializers.BooleanField(source="is_safety")

    class Meta:
        model = Category
        fields = ["id", "name", "dept", "severity", "slaHours", "safety", "color"]


class AuditLogSerializer(serializers.ModelSerializer):
    """Shape of the demo's audit.json."""

    id = serializers.SerializerMethodField()
    at = serializers.SerializerMethodField()
    actor = serializers.CharField(source="actor_name")
    entityId = serializers.CharField(source="entity_id")

    class Meta:
        model = AuditLog
        fields = ["id", "at", "actor", "role", "action", "entity", "entityId", "details", "ip"]

    def get_id(self, obj):
        return obj.code or f"AU-{obj.pk:05d}"

    def get_at(self, obj):
        return iso(obj.at)
