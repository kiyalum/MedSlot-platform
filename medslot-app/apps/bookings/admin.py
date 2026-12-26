from django.contrib import admin

from .models import AuditLog, Booking, LabResult, Order


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "patient",
        "doctor",
        "procedure",
        "slot",
        "status",
        "created_at",
    )
    list_filter = ("status", "procedure", "created_at")
    search_fields = (
        "patient__email",
        "doctor__email",
        "procedure__code",
        "procedure__name",
    )
    ordering = ("-created_at",)
    list_select_related = ("patient", "doctor", "procedure", "slot")
    date_hierarchy = "created_at"
    list_per_page = 50
    actions = ("confirm_bookings", "cancel_bookings")

    @admin.action(description="Confirm selected bookings")
    def confirm_bookings(self, request, queryset):
        updated = queryset.update(status=Booking.Status.CONFIRMED)
        self.message_user(request, f"Bookings confirmed: {updated}")

    @admin.action(description="Cancel selected bookings")
    def cancel_bookings(self, request, queryset):
        updated = queryset.update(status=Booking.Status.CANCELLED)
        self.message_user(request, f"Bookings cancelled: {updated}")


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "external_id",
        "booking",
        "status",
        "created_at",
    )
    list_filter = ("status", "created_at")
    search_fields = (
        "external_id",
        "booking__patient__email",
        "booking__doctor__email",
    )
    ordering = ("-created_at",)
    list_select_related = ("booking", "booking__patient", "booking__doctor")
    readonly_fields = ("created_at",)
    list_per_page = 50
    actions = ("mark_sent_to_lab", "mark_completed", "mark_failed")

    @admin.action(description="Mark selected orders as sent to lab")
    def mark_sent_to_lab(self, request, queryset):
        updated = queryset.update(status=Order.Status.SENT_TO_LAB)
        self.message_user(request, f"Orders updated: {updated}")

    @admin.action(description="Mark selected orders as completed")
    def mark_completed(self, request, queryset):
        updated = queryset.update(status=Order.Status.COMPLETED)
        self.message_user(request, f"Orders updated: {updated}")

    @admin.action(description="Mark selected orders as failed")
    def mark_failed(self, request, queryset):
        updated = queryset.update(status=Order.Status.FAILED)
        self.message_user(request, f"Orders updated: {updated}")


@admin.register(LabResult)
class LabResultAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "order",
        "status",
        "updated_at",
        "created_at",
    )
    list_filter = ("status", "created_at", "updated_at")
    search_fields = ("order__external_id", "summary")
    ordering = ("-updated_at",)
    list_select_related = ("order",)
    readonly_fields = ("created_at", "updated_at")
    list_per_page = 50
    actions = ("mark_ready", "mark_reviewed")

    @admin.action(description="Mark selected results as ready")
    def mark_ready(self, request, queryset):
        updated = queryset.update(status=LabResult.Status.READY)
        self.message_user(request, f"Lab results updated: {updated}")

    @admin.action(description="Mark selected results as reviewed")
    def mark_reviewed(self, request, queryset):
        updated = queryset.update(status=LabResult.Status.REVIEWED)
        self.message_user(request, f"Lab results updated: {updated}")


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "action",
        "object_type",
        "object_id",
        "actor",
        "correlation_id",
        "created_at",
    )
    list_filter = ("action", "object_type", "created_at")
    search_fields = (
        "action",
        "object_id",
        "correlation_id",
        "actor__email",
    )
    ordering = ("-created_at",)
    list_select_related = ("actor",)
    readonly_fields = (
        "actor",
        "action",
        "object_type",
        "object_id",
        "correlation_id",
        "created_at",
    )
    list_per_page = 50

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False
