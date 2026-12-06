from django.contrib import admin

from .models import ImportBatch, ImportRow


@admin.register(ImportBatch)
class ImportBatchAdmin(admin.ModelAdmin):
    list_display = ["code", "file_name", "uploaded_by_name", "at", "rows", "valid", "synthetic"]
    search_fields = ["code", "file_name"]


@admin.register(ImportRow)
class ImportRowAdmin(admin.ModelAdmin):
    list_display = ["batch", "row_number", "complaint"]
    list_filter = ["batch"]
    raw_id_fields = ["complaint"]
