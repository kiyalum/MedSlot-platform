import uuid

from django.contrib import messages
from django.db import transaction
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST

from .models import DeadLetterEvent, FaultConfig
from .tasks import deliver_lab_webhook


def _get_or_create_fault_config() -> FaultConfig:
    cfg = FaultConfig.objects.order_by("-updated_at").first()
    if cfg is None:
        cfg = FaultConfig.objects.create(active=True, mode="ok", delay_seconds=0.0)
    return cfg


@require_GET
def dashboard_view(request):
    fault_config = _get_or_create_fault_config()
    counts = dict(
        DeadLetterEvent.objects.values_list("status").annotate(total=Count("id"))
    )
    recent_dlq = DeadLetterEvent.objects.order_by("-created_at")[:10]

    context = {
        "fault_config": fault_config,
        "fault_modes": FaultConfig.MODES,
        "stats": {
            "pending": counts.get("PENDING", 0),
            "replaying": counts.get("REPLAYING", 0),
            "replayed": counts.get("REPLAYED", 0),
            "total": sum(counts.values()),
        },
        "recent_dlq": recent_dlq,
    }
    return render(request, "delivery/dashboard.html", context)


@require_POST
def update_fault_config_view(request):
    fault_config = _get_or_create_fault_config()
    mode = request.POST.get("mode", fault_config.mode)
    valid_modes = {m[0] for m in FaultConfig.MODES}
    if mode not in valid_modes:
        messages.error(request, _("Невідомий режим FaultConfig."))
        return redirect("delivery_ui:dashboard")

    active = request.POST.get("active") == "on"
    try:
        delay_seconds = max(0.0, float(request.POST.get("delay_seconds", "0")))
    except ValueError:
        messages.error(request, _("Некоректне значення затримки."))
        return redirect("delivery_ui:dashboard")

    fault_config.mode = mode
    fault_config.active = active
    fault_config.delay_seconds = delay_seconds
    fault_config.save(update_fields=["mode", "active", "delay_seconds", "updated_at"])

    messages.success(request, _("Конфігурацію збоїв оновлено."))
    return redirect("delivery_ui:dashboard")


@require_POST
def trigger_test_delivery_view(request):
    event_id = (request.POST.get("event_id") or "").strip() or f"evt-{uuid.uuid4().hex[:12]}"
    correlation_id = (request.POST.get("correlation_id") or "").strip() or uuid.uuid4().hex
    order_code = (request.POST.get("order_code") or "ORD-DEMO-001").strip()
    result_status = (request.POST.get("result_status") or "COMPLETED").strip()

    payload = {
        "event_id": event_id,
        "correlation_id": correlation_id,
        "order_code": order_code,
        "status": result_status,
        "source": "lab_gateway_ui_test",
    }

    deliver_lab_webhook.apply_async(
        kwargs={
            "event_id": event_id,
            "payload": payload,
            "correlation_id": correlation_id,
        },
        queue="webhooks",
    )

    messages.info(
        request,
        _("Тестову доставку поставлено в чергу: %(event_id)s") % {"event_id": event_id},
    )
    return redirect("delivery_ui:dashboard")


@require_GET
def dlq_list_view(request):
    status_filter = (request.GET.get("status") or "").strip().upper()
    query = (request.GET.get("q") or "").strip()

    qs = DeadLetterEvent.objects.order_by("-created_at")
    valid_statuses = {s[0] for s in DeadLetterEvent.STATUSES}
    if status_filter in valid_statuses:
        qs = qs.filter(status=status_filter)

    if query:
        q_lower = query.lower()
        matching_ids = [
            ev.pk
            for ev in qs.only("pk", "event_id", "headers", "payload")
            if q_lower in (ev.event_id or "").lower()
               or q_lower in str((ev.headers or {}).get("X-Request-ID", "")).lower()
               or q_lower in str((ev.headers or {}).get("x-request-id", "")).lower()
               or q_lower in str((ev.payload or {}).get("correlation_id", "")).lower()
        ]
        qs = qs.filter(pk__in=matching_ids)

    counts = dict(
        DeadLetterEvent.objects.values_list("status").annotate(total=Count("id"))
    )

    context = {
        "events": qs[:100],
        "status_filter": status_filter,
        "status_choices": DeadLetterEvent.STATUSES,
        "query": query,
        "stats": {
            "pending": counts.get("PENDING", 0),
            "replaying": counts.get("REPLAYING", 0),
            "replayed": counts.get("REPLAYED", 0),
        },
    }
    return render(request, "delivery/dlq.html", context)


@require_POST
def dlq_replay_view(request, pk: int):
    with transaction.atomic():
        dlq = get_object_or_404(DeadLetterEvent.objects.select_for_update(), pk=pk)
        if dlq.status == "REPLAYING":
            messages.warning(
                request,
                _("Подія %(event_id)s уже виконується (REPLAYING).") % {"event_id": dlq.event_id},
            )
            return redirect("delivery_ui:dlq_list")
        dlq.status = "REPLAYING"
        dlq.save(update_fields=["status"])

    headers = dlq.headers or {}
    corr_id = (
        headers.get("X-Request-ID")
        or headers.get("x-request-id")
        or (dlq.payload or {}).get("correlation_id", "")
    )

    deliver_lab_webhook.apply_async(
        kwargs={
            "event_id": dlq.event_id,
            "payload": dlq.payload,
            "correlation_id": corr_id,
            "force_dlq_id": dlq.pk,
        },
        queue="webhooks",
    )

    messages.success(
        request,
        _("Replay запущено для %(event_id)s.") % {"event_id": dlq.event_id},
    )
    return redirect("delivery_ui:dlq_list")
