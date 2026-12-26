from django.contrib import admin

from .models import WebhookEvent


@admin.register(WebhookEvent)
class WebhookEventAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "event_id",
        "processed",
        "short_payload_hash",
        "received_at",
    )
    list_filter = ("processed", "received_at")
    search_fields = ("event_id", "payload_hash")
    ordering = ("-received_at",)
    readonly_fields = ("event_id", "payload_hash", "received_at")
    list_per_page = 50
    actions = ("mark_as_processed", "mark_as_unprocessed")

    @admin.display(description="Payload hash")
    def short_payload_hash(self, obj: WebhookEvent) -> str:
        return f"{obj.payload_hash[:12]}..." if obj.payload_hash else ""

    @admin.action(description="Mark selected events as processed")
    def mark_as_processed(self, request, queryset):
        updated = queryset.update(processed=True)
        self.message_user(request, f"Events updated: {updated}")

    @admin.action(description="Mark selected events as unprocessed")
    def mark_as_unprocessed(self, request, queryset):
        updated = queryset.update(processed=False)
        self.message_user(request, f"Events updated: {updated}")

    def has_add_permission(self, request) -> bool:
        return False
