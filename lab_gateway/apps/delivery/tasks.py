import hashlib
import hmac
import json
import random
import time

import requests
from celery import shared_task
from django.conf import settings
from django.utils import timezone

from apps.delivery.models import DeadLetterEvent, FaultConfig


def sign_payload(raw_body: bytes, secret: str) -> tuple[str, str]:
    ts = str(int(time.time()))
    sig = hmac.new(
        secret.encode("utf-8"), f"{ts}.".encode() + raw_body, hashlib.sha256
    ).hexdigest()
    return ts, f"sha256={sig}"


@shared_task(bind=True, max_retries=5, acks_late=True)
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
            time.sleep(max(fault.delay_seconds if fault else 3.0, 3.0))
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
        return {"status": "delivered", "code": resp.status_code}

    except Exception as exc: # noqa: BLE001
        if self.request.retries >= self.max_retries:
            DeadLetterEvent.objects.update_or_create(
                event_id=event_id,
                defaults={
                    "target_url": target_url,
                    "payload": body_dict,
                    "headers": {"X-Request-ID": correlation_id},
                    "last_error": str(exc),
                    "attempts": self.request.retries + 1,
                    "status": "PENDING",
                },
            )
            return {"status": "dlq", "error": str(exc)}

        countdown = min((2**self.request.retries) + random.uniform(0.1, 1.0), 60.0)
        raise self.retry(exc=exc, countdown=countdown)
