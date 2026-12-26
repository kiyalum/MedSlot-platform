from django.contrib import admin

from .models import Procedure, TimeSlot


@admin.register(Procedure)
class ProcedureAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "code",
        "name",
        "duration_minutes",
        "is_active",
    )
    list_filter = ("is_active", "duration_minutes")
    search_fields = ("code", "name", "description")
    ordering = ("code",)
    list_per_page = 50
    actions = ("activate_procedures", "deactivate_procedures")

    @admin.action(description="Activate selected procedures")
    def activate_procedures(self, request, queryset):
        updated = queryset.update(is_active=True)
        self.message_user(request, f"Procedures activated: {updated}")

    @admin.action(description="Deactivate selected procedures")
    def deactivate_procedures(self, request, queryset):
        updated = queryset.update(is_active=False)
        self.message_user(request, f"Procedures deactivated: {updated}")


@admin.register(TimeSlot)
class TimeSlotAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "procedure",
        "doctor",
        "start_at",
        "end_at",
        "is_booked",
    )
    list_filter = ("is_booked", "procedure", "start_at")
    search_fields = ("procedure__code", "procedure__name", "doctor__email")
    ordering = ("-start_at",)
    list_select_related = ("procedure", "doctor")
    date_hierarchy = "start_at"
    list_per_page = 50
    actions = ("mark_as_booked", "mark_as_available")

    @admin.action(description="Mark selected slots as booked")
    def mark_as_booked(self, request, queryset):
        updated = queryset.update(is_booked=True)
        self.message_user(request, f"Slots updated: {updated}")

    @admin.action(description="Mark selected slots as available")
    def mark_as_available(self, request, queryset):
        updated = queryset.update(is_booked=False)
        self.message_user(request, f"Slots updated: {updated}")
