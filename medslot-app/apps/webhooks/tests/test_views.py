import hashlib
import hmac
import json
import time

import pytest
from django.utils import timezone
from rest_framework.test import APIRequestFactory

from apps.bookings.models import AuditLog, Booking, LabResult, Order
from apps.catalog.models import Procedure, TimeSlot
from apps.webhooks.models import WebhookEvent
from apps.webhooks.views import IdempotentWebhookView


def _sign(raw_body: bytes, secret: str = "medslot-test-secret", ts: int | None = None):
    ts_int = int(time.time()) if ts is None else ts
    sig = hmac.new(
        secret.encode("utf-8"),
        f"{ts_int}.".encode() + raw_body,
        hashlib.sha256,
    ).hexdigest()
    return str(ts_int), f"sha256={sig}"


@pytest.fixture
def sample_order(patient_user, doctor_user):
    proc = Procedure.objects.create(code="CBC", name="Complete Blood Count")
    now = timezone.now()
    slot = TimeSlot.objects.create(
        procedure=proc, doctor=doctor_user, start_at=now, end_at=now
    )
    booking = Booking.objects.create(
        patient=patient_user, doctor=doctor_user, procedure=proc, slot=slot
    )
    return Order.objects.create(booking=booking, external_id="EXT-777")


@pytest.mark.django_db
class TestIdempotentWebhookView:
    def test_rejects_invalid_signature_and_missing_headers(self):
        factory = APIRequestFactory()
        view = IdempotentWebhookView.as_view()

        req = factory.post("/webhooks/lab/", data=b"{}", content_type="application/json")
        resp = view(req)
        assert resp.status_code == 401
        assert "missing_headers" in resp.data["detail"]

        raw = b'{"event_id":"e1"}'
        ts, _ = _sign(raw, secret="wrong-secret")
        req2 = factory.post(
            "/webhooks/lab/",
            data=raw,
            content_type="application/json",
            HTTP_X_SIGNATURE_256="sha256=deadbeef",
            HTTP_X_TIMESTAMP=ts,
        )
        resp2 = view(req2)
        assert resp2.status_code == 401
        assert "invalid_signature" in resp2.data["detail"]

    def test_requires_event_id_or_idempotency_key(self):
        factory = APIRequestFactory()
        view = IdempotentWebhookView.as_view()
        raw = json.dumps({"order_external_id": "EXT-777"}).encode()
        ts, sig = _sign(raw)

        req = factory.post(
            "/webhooks/lab/",
            data=raw,
            content_type="application/json",
            HTTP_X_SIGNATURE_256=sig,
            HTTP_X_TIMESTAMP=ts,
        )
        resp = view(req)
        assert resp.status_code == 400

    def test_processes_webhook_creates_result_and_ignores_duplicate(self, sample_order):
        factory = APIRequestFactory()
        view = IdempotentWebhookView.as_view()
        body = {
            "event_id": "evt-900",
            "order_external_id": sample_order.external_id,
            "status": "READY",
            "summary": "All normal",
        }
        raw = json.dumps(body).encode()
        ts, sig = _sign(raw)

        req1 = factory.post(
            "/webhooks/lab/",
            data=raw,
            content_type="application/json",
            HTTP_X_SIGNATURE_256=sig,
            HTTP_X_TIMESTAMP=ts,
            HTTP_IDEMPOTENCY_KEY="evt-900",
        )
        resp1 = view(req1)
        assert resp1.status_code == 202

        sample_order.refresh_from_db()
        assert sample_order.status == "COMPLETED"
        result = LabResult.objects.get(order=sample_order)
        assert result.summary == "All normal"
        assert WebhookEvent.objects.get(event_id="evt-900").processed is True
        assert AuditLog.objects.filter(action="webhook.lab_result_processed").count() == 1

        # Повторний запит з тим самим event_id -> 200 duplicate_ignored
        req2 = factory.post(
            "/webhooks/lab/",
            data=raw,
            content_type="application/json",
            HTTP_X_SIGNATURE_256=sig,
            HTTP_X_TIMESTAMP=ts,
            HTTP_IDEMPOTENCY_KEY="evt-900",
        )
        resp2 = view(req2)
        assert resp2.status_code == 200
        assert resp2.data["status"] == "duplicate_ignored"
