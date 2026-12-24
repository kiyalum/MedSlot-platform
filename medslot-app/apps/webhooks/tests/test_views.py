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


def _sign(
    raw_body: bytes, secret: str = "medslot-test-secret", ts: int | None = None
) -> tuple[str, str]:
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

        req = factory.post(
            "/webhooks/lab/", data=b"{}", content_type="application/json"
        )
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

    def test_rejects_expired_timestamp_invalid_json_and_missing_order(
        self, sample_order
    ):
        factory = APIRequestFactory()
        view = IdempotentWebhookView.as_view()

        # 1. Прострочений timestamp
        raw_ok = json.dumps(
            {"event_id": "e-exp", "order_external_id": sample_order.external_id}
        ).encode()
        expired_ts, expired_sig = _sign(raw_ok, ts=int(time.time()) - 600)
        req_exp = factory.post(
            "/webhooks/lab/",
            data=raw_ok,
            content_type="application/json",
            HTTP_X_SIGNATURE_256=expired_sig,
            HTTP_X_TIMESTAMP=expired_ts,
        )
        resp_exp = view(req_exp)
        assert resp_exp.status_code == 401
        assert "expired_timestamp" in resp_exp.data["detail"]

        # 2. Невалідний JSON
        now_ts, sig_json = _sign(b"{not-json")
        req_json = factory.post(
            "/webhooks/lab/",
            data=b"{not-json",
            content_type="application/json",
            HTTP_X_SIGNATURE_256=sig_json,
            HTTP_X_TIMESTAMP=now_ts,
        )
        assert view(req_json).status_code == 400

        # 3. Неіснуюче замовлення
        missing_body = json.dumps(
            {"event_id": "e-404", "order_external_id": "NO-SUCH-ORDER"}
        ).encode()
        ts_404, sig_404 = _sign(missing_body)
        req_404 = factory.post(
            "/webhooks/lab/",
            data=missing_body,
            content_type="application/json",
            HTTP_X_SIGNATURE_256=sig_404,
            HTTP_X_TIMESTAMP=ts_404,
            HTTP_IDEMPOTENCY_KEY="e-404",
        )
        assert view(req_404).status_code == 404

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
            HTTP_X_REQUEST_ID="req-900",
        )
        resp1 = view(req1)
        assert resp1.status_code == 202

        sample_order.refresh_from_db()
        assert sample_order.status == "COMPLETED"
        result = LabResult.objects.get(order=sample_order)
        assert result.summary == "All normal"
        assert WebhookEvent.objects.get(event_id="evt-900").processed is True
        audit = AuditLog.objects.get(action="webhook.lab_result_processed")
        assert audit.correlation_id == "req-900"

        # Повторний запит з тим самим event_id (навіть зі зміненим summary) -> 200 duplicate_ignored
        dup_body = {**body, "summary": "Mutated duplicate"}
        dup_raw = json.dumps(dup_body).encode()
        dup_ts, dup_sig = _sign(dup_raw)
        req2 = factory.post(
            "/webhooks/lab/",
            data=dup_raw,
            content_type="application/json",
            HTTP_X_SIGNATURE_256=dup_sig,
            HTTP_X_TIMESTAMP=dup_ts,
            HTTP_IDEMPOTENCY_KEY="evt-900",
            HTTP_X_REQUEST_ID="req-900-dup",
        )
        resp2 = view(req2)
        assert resp2.status_code == 200
        assert resp2.data["status"] == "duplicate_ignored"
        assert LabResult.objects.get(order=sample_order).summary == "All normal"
        assert (
            AuditLog.objects.filter(action="webhook.lab_result_processed").count() == 1
        )
