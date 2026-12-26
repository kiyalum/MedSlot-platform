from django.contrib import admin

from .models import LabOrder


@admin.register(LabOrder)
class LabOrderAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "external_id",
        "patient_ref",
        "procedure_code",
        "status",
        "created_at",
    )
    list_filter = ("status", "procedure_code", "created_at")
    search_fields = ("external_id", "patient_ref", "procedure_code")
    ordering = ("-created_at",)
    readonly_fields = ("created_at",)
    date_hierarchy = "created_at"
    list_per_page = 50
    actions = ("mark_received", "mark_processing", "mark_completed", "mark_failed")

    @admin.action(description="Mark selected lab orders as RECEIVED")
    def mark_received(self, request, queryset):
        updated = queryset.update(status="RECEIVED")
        self.message_user(request, f"Lab orders updated: {updated}")

    @admin.action(description="Mark selected lab orders as PROCESSING")
    def mark_processing(self, request, queryset):
        updated = queryset.update(status="PROCESSING")
        self.message_user(request, f"Lab orders updated: {updated}")

    @admin.action(description="Mark selected lab orders as COMPLETED")
    def mark_completed(self, request, queryset):
        updated = queryset.update(status="COMPLETED")
        self.message_user(request, f"Lab orders updated: {updated}")

    @admin.action(description="Mark selected lab orders as FAILED")
    def mark_failed(self, request, queryset):
        updated = queryset.update(status="FAILED")
        self.message_user(request, f"Lab orders updated: {updated}")
