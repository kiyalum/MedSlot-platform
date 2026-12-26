import hashlib
import hmac
import json

import pytest
import responses
from celery.exceptions import Retry

from apps.delivery.models import DeadLetterEvent, FaultConfig
from apps.delivery.tasks import deliver_lab_webhook, sign_payload


def test_sign_payload_matches_hmac_sha256():
    raw = b'{"event_id":"1"}'
    ts, sig = sign_payload(raw, "secret-key")
    assert ts.isdigit()
    assert sig.startswith("sha256=")
    expected = hmac.new(
        b"secret-key", f"{ts}.".encode() + raw, hashlib.sha256
    ).hexdigest()
    assert sig == f"sha256={expected}"


@pytest.mark.django_db
@responses.activate
def test_deliver_lab_webhook_success_and_marks_dlq_replayed():
    dlq = DeadLetterEvent.objects.create(
        event_id="evt-1",
        target_url="http://medslot.local/webhooks/lab",
        payload={"event_id": "evt-1"},
        last_error="500",
        attempts=6,
    )
    responses.add(
        responses.POST,
        "http://medslot.local/webhooks/lab",
        json={"ok": True},
        status=200,
    )

    result = deliver_lab_webhook.apply(
        args=["evt-1", {"event_id": "evt-1", "status": "READY"}],
        kwargs={"correlation_id": "corr-1", "force_dlq_id": dlq.pk},
    ).get()

    assert result == {"status": "delivered", "code": 200}
    dlq.refresh_from_db()
    assert dlq.status == "REPLAYED"
    assert dlq.replayed_at is not None

    req = responses.calls[0].request
    assert req.headers["Idempotency-Key"] == "evt-1"
    assert req.headers["X-Request-ID"] == "corr-1"
    assert req.headers["Authorization"] == "Bearer test-service-jwt"
    assert req.headers["X-Signature-256"].startswith("sha256=")


@pytest.mark.django_db
@responses.activate
def test_deliver_lab_webhook_duplicate_mode_keeps_payload_event_id():
    FaultConfig.objects.create(active=True, mode="duplicate")
    responses.add(responses.POST, "http://medslot.local/webhooks/lab", status=202)

    result = deliver_lab_webhook.apply(
        args=["new-evt-id", {"event_id": "old-evt-id", "status": "READY"}],
    ).get()

    assert result == {"status": "delivered", "code": 202}
    body = json.loads(responses.calls[0].request.body)
    assert body["event_id"] == "old-evt-id"
    assert responses.calls[0].request.headers["Idempotency-Key"] == "old-evt-id"


@pytest.mark.django_db
@responses.activate
def test_deliver_lab_webhook_bad_signature_uses_wrong_secret():
    FaultConfig.objects.create(active=True, mode="bad_signature")
    responses.add(responses.POST, "http://medslot.local/webhooks/lab", status=200)

    deliver_lab_webhook.apply(
        args=["evt-sig", {"event_id": "evt-sig"}],
    ).get()

    req = responses.calls[0].request
    raw = req.body.encode("utf-8") if isinstance(req.body, str) else req.body
    ts = req.headers["X-Timestamp"]
    expected_wrong = (
        "sha256="
        + hmac.new(b"wrong-secret", f"{ts}.".encode() + raw, hashlib.sha256).hexdigest()
    )
    assert req.headers["X-Signature-256"] == expected_wrong


@pytest.mark.django_db
def test_deliver_lab_webhook_retries_before_max_retries(monkeypatch):
    FaultConfig.objects.create(active=True, mode="500")
    retry_calls = []

    def fake_retry(exc=None, countdown=None, **_kwargs):
        retry_calls.append((exc, countdown))
        raise Retry(exc=exc)

    monkeypatch.setattr(deliver_lab_webhook, "retry", fake_retry)

    res = deliver_lab_webhook.apply(
        args=("evt-retry", {"event_id": "evt-retry"}),
    )

    assert len(retry_calls) == 1
    exc, countdown = retry_calls[0]
    assert isinstance(exc, Exception)
    assert countdown is not None
    assert res.status == "RETRY"
    assert isinstance(res.result, Retry)
    assert DeadLetterEvent.objects.filter(event_id="evt-retry").count() == 0


@pytest.mark.django_db
def test_deliver_lab_webhook_moves_to_dlq_after_max_retries(monkeypatch):
    FaultConfig.objects.create(active=True, mode="503")

    deliver_lab_webhook.push_request(retries=deliver_lab_webhook.max_retries)
    try:
        result = deliver_lab_webhook.run(
            "evt-dlq-max",
            {"event_id": "evt-dlq-max", "status": "READY"},
            correlation_id="corr-dlq",
        )
    finally:
        deliver_lab_webhook.pop_request()

    assert result["status"] == "dlq"
    dlq = DeadLetterEvent.objects.get(event_id="evt-dlq-max")
    assert dlq.status == "PENDING"
    assert dlq.attempts == deliver_lab_webhook.max_retries + 1
    assert dlq.headers == {
        "X-Request-ID": "corr-dlq",
        "attempt": deliver_lab_webhook.max_retries + 1,
        "mode": "503",
    }
    assert "503" in dlq.last_error
