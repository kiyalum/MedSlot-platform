import pytest
from django.urls import reverse

from apps.delivery.models import DeadLetterEvent, FaultConfig


@pytest.mark.django_db
class TestOrderIntakeView:
    def test_intake_queues_webhook_with_correlation_header(
        self, api_client, monkeypatch
    ):
        calls = []

        def fake_delay(*args, **kwargs):
            calls.append(
                (
                    args[0],
                    args[1],
                    kwargs.get("correlation_id", ""),
                    kwargs.get("force_dlq_id"),
                )
            )

        monkeypatch.setattr("apps.orders.views.deliver_lab_webhook.delay", fake_delay)

        url = reverse("orders:order-intake")
        resp = api_client.post(
            url,
            data={"order_external_id": "EXT-42"},
            format="json",
            HTTP_X_REQUEST_ID="req-123",
        )

        assert resp.status_code == 202
        assert resp.data["queued"] is True
        assert resp.data["correlation_id"] == "req-123"
        assert len(calls) == 1
        event_id, payload, corr_id, force_dlq_id = calls[0]
        assert resp.data["event_id"] == event_id
        assert corr_id == "req-123"
        assert force_dlq_id is None
        assert payload["order_external_id"] == "EXT-42"
        assert payload["status"] == "READY"
        assert payload["event_id"] == event_id

    def test_intake_generates_correlation_id_if_missing(self, api_client, monkeypatch):
        monkeypatch.setattr(
            "apps.orders.views.deliver_lab_webhook.delay", lambda *_a, **_kw: None
        )

        resp = api_client.post(
            reverse("orders:order-intake"),
            data={"order_external_id": "EXT-43", "status": "PARTIAL"},
            format="json",
        )

        assert resp.status_code == 202
        assert resp.data["correlation_id"]


@pytest.mark.django_db
class TestFaultConfigView:
    def test_create_fault_config_defaults(self, api_client):
        resp = api_client.post(reverse("orders:fault-config"), data={}, format="json")

        assert resp.status_code == 201
        cfg = FaultConfig.objects.get(pk=resp.data["id"])
        assert cfg.active is True
        assert cfg.mode == "ok"
        assert cfg.delay_seconds == 0.0

    def test_create_fault_config_custom(self, api_client):
        resp = api_client.post(
            reverse("orders:fault-config"),
            data={"active": False, "mode": "503", "delay_seconds": 1.5},
            format="json",
        )

        assert resp.status_code == 201
        assert resp.data["active"] is False
        assert resp.data["mode"] == "503"


@pytest.mark.django_db
class TestDeadLetterReplayView:
    def test_replay_existing_dlq_uses_request_header(self, api_client, monkeypatch):
        dlq = DeadLetterEvent.objects.create(
            event_id="evt-dlq-1",
            target_url="http://medslot.local/webhooks/lab",
            payload={"event_id": "evt-dlq-1", "status": "READY"},
            headers={"X-Request-ID": "orig-req"},
            last_error="boom",
            attempts=6,
        )
        calls = []

        def fake_delay(*args, **kwargs):
            calls.append(
                (
                    args[0],
                    args[1],
                    kwargs.get("correlation_id", ""),
                    kwargs.get("force_dlq_id"),
                )
            )

        monkeypatch.setattr("apps.orders.views.deliver_lab_webhook.delay", fake_delay)

        url = reverse("orders:dlq-replay", kwargs={"pk": dlq.pk})
        resp = api_client.post(url, HTTP_X_REQUEST_ID="replay-req")

        assert resp.status_code == 202
        assert resp.data == {"replayed": True, "event_id": "evt-dlq-1"}
        assert calls == [
            (
                "evt-dlq-1",
                {"event_id": "evt-dlq-1", "status": "READY"},
                "replay-req",
                dlq.pk,
            )
        ]

    def test_replay_fallback_to_dlq_header(self, api_client, monkeypatch):
        dlq = DeadLetterEvent.objects.create(
            event_id="evt-dlq-2",
            target_url="http://medslot.local/webhooks/lab",
            payload={"event_id": "evt-dlq-2"},
            headers={"X-Request-ID": "saved-req"},
            last_error="boom",
            attempts=6,
        )
        captured = {}

        def fake_delay(*_args, **kwargs):
            captured["correlation_id"] = kwargs.get("correlation_id", "")

        monkeypatch.setattr("apps.orders.views.deliver_lab_webhook.delay", fake_delay)

        resp = api_client.post(reverse("orders:dlq-replay", kwargs={"pk": dlq.pk}))
        assert resp.status_code == 202
        assert captured["correlation_id"] == "saved-req"

    def test_replay_missing_dlq_returns_404(self, api_client):
        resp = api_client.post(reverse("orders:dlq-replay", kwargs={"pk": 999999}))
        assert resp.status_code == 404
