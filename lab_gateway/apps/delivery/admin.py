from django.contrib import admin, messages

from .models import DeadLetterEvent, FaultConfig
from .tasks import deliver_lab_webhook


@admin.register(FaultConfig)
class FaultConfigAdmin(admin.ModelAdmin):
    list_display = ("id", "active", "mode", "delay_seconds", "updated_at")
    list_filter = ("active", "mode")
    list_editable = ("active", "mode", "delay_seconds")


@admin.register(DeadLetterEvent)
class DeadLetterEventAdmin(admin.ModelAdmin):
    list_display = (
        "event_id",
        "status",
        "attempts",
        "target_url",
        "created_at",
        "replayed_at",
    )
    list_filter = ("status", "created_at")
    search_fields = ("event_id", "target_url", "last_error")
    readonly_fields = ("created_at", "replayed_at")
    actions = ("replay_selected_events",)

    def changelist_view(self, request, extra_context=None):
        extra_context = extra_context or {}
        extra_context["pending_dlq_count"] = DeadLetterEvent.objects.filter(
            status="PENDING"
        ).count()
        return super().changelist_view(request, extra_context=extra_context)

    @admin.action(description="Replay selected DLQ events")
    def replay_selected_events(self, request, queryset):
        count = 0
        for dlq in queryset.filter(status="PENDING"):
            corr_id = (dlq.headers or {}).get("X-Request-ID", "")
            deliver_lab_webhook.delay(
                event_id=dlq.event_id,
                payload=dlq.payload,
                correlation_id=corr_id,
                force_dlq_id=dlq.pk,
            )
            count += 1
        self.message_user(
            request,
            f"Queued {count} DLQ event(s) for replay.",
            level=messages.SUCCESS
        )
