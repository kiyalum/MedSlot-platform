import hashlib
import hmac
import json
import logging
import random
import time
from datetime import timedelta

import requests
from celery import shared_task
from django.conf import settings
from django.utils import timezone

from apps.delivery.models import DeadLetterEvent, FaultConfig

logger = logging.getLogger(__name__)


@shared_task
def check_dlq_pending_alert(stale_minutes: int = 15):
    threshold = timezone.now() - timedelta(minutes=stale_minutes)
    pending_qs = DeadLetterEvent.objects.filter(status="PENDING")
    total_pending = pending_qs.count()
    stale_pending = pending_qs.filter(created_at__lt=threshold).count()

    if total_pending > 0:
        logger.warning(
            "DLQ alert: pending=%s stale_gt_%sm=%s",
            total_pending,
            stale_minutes,
            stale_pending,
        )
    return {"pending": total_pending, "stale": stale_pending}


def sign_payload(raw_body: bytes, secret: str) -> tuple[str, str]:
    ts = str(int(time.time()))
    sig = hmac.new(
        secret.encode("utf-8"), f"{ts}.".encode() + raw_body, hashlib.sha256
    ).hexdigest()
    return ts, f"sha256={sig}"


@shared_task(bind=True, max_retries=5, acks_late=True,
             soft_time_limit=15, time_limit=30)
def deliver_lab_webhook(
    self,
    event_id: str,
    payload: dict,
    correlation_id: str = "",
    force_dlq_id: int | None = None,
):
    fault = FaultConfig.objects.filter(active=True).order_by("-updated_at").first()
    mode = fault.mode if fault else "ok"

    body_dict = dict(payload)
    body_dict["event_id"] = payload["event_id"] if mode == "duplicate" else event_id
    order_ext_id = str(body_dict.get("order_external_id", ""))
    attempt = self.request.retries + 1

    raw_body = json.dumps(body_dict, sort_keys=True).encode("utf-8")

    secret = "wrong-secret" if mode == "bad_signature" else settings.WEBHOOK_HMAC_SECRET
    ts, signature = sign_payload(raw_body, secret)

    headers = {
        "Content-Type": "application/json",
        "X-Signature-256": signature,
        "X-Timestamp": ts,
        "Idempotency-Key": body_dict["event_id"],
        "X-Request-ID": correlation_id,
        "Authorization": f"Bearer {settings.SERVICE_JWT_TOKEN}",
    }

    target_url = settings.MEDSLOT_WEBHOOK_URL
    timeout = 2.0 if mode == "timeout" else 5.0

    try:
        if mode == "timeout":
            capped_delay = min(max(float(fault.delay_seconds or 0.0), 0.5), 2.5)
            time.sleep(capped_delay)
        if mode in ("500", "503"):
            raise requests.HTTPError(f"Simulated {mode} from lab gateway")

        resp = requests.post(
            target_url, data=raw_body, headers=headers, timeout=timeout
        )
        if resp.status_code >= 500:
            resp.raise_for_status()

        if force_dlq_id:
            DeadLetterEvent.objects.filter(pk=force_dlq_id).update(
                status="REPLAYED", replayed_at=timezone.now()
            )
        else:
            DeadLetterEvent.objects.filter(event_id=event_id, status="PENDING").update(
                status="REPLAYED", replayed_at=timezone.now()
            )

        logger.info(
            "webhook_delivered",
            extra={
                "request_id": correlation_id,
                "event_id": event_id,
                "order_external_id": order_ext_id,
                "attempt": attempt,
                "mode": mode,
                "status_code": resp.status_code,
            },
        )
        return {"status": "delivered", "code": resp.status_code}

    except Exception as exc:  # noqa: BLE001
        status_code = getattr(getattr(exc, "response", None), "status_code", None)

        if self.request.retries >= self.max_retries:
            dlq_obj, _ = DeadLetterEvent.objects.update_or_create(
                event_id=event_id,
                defaults={
                    "target_url": target_url,
                    "payload": body_dict,
                    "headers": {
                        "X-Request-ID": correlation_id,
                        "attempt": attempt,
                        "mode": mode,
                    },
                    "last_error": str(exc),
                    "attempts": attempt,
                    "status": "PENDING",
                },
            )
            logger.error(
                "webhook_dlq_stored",
                extra={
                    "request_id": correlation_id,
                    "event_id": event_id,
                    "order_external_id": order_ext_id,
                    "attempt": attempt,
                    "mode": mode,
                    "status_code": status_code,
                    "dlq_id": dlq_obj.pk,
                },
            )
            return {"status": "dlq", "error": str(exc)}

        logger.warning(
            "webhook_retry",
            extra={
                "request_id": correlation_id,
                "event_id": event_id,
                "order_external_id": order_ext_id,
                "attempt": attempt,
                "mode": mode,
                "status_code": status_code,
            },
        )
        countdown = min((2**self.request.retries) + random.uniform(0.1, 1.0), 60.0)
        raise self.retry(exc=exc, countdown=countdown)
