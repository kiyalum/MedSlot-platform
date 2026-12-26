from datetime import timedelta
from unittest.mock import MagicMock, patch

import pytest
import requests
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.delivery.models import DeadLetterEvent, FaultConfig
from apps.delivery.tasks import check_dlq_pending_alert, deliver_lab_webhook

User = get_user_model()


@pytest.fixture
def admin_client():
    admin = User.objects.create_superuser(
        username="admin_dlq",
        email="admin@example.com",
        password="StrongPassword123!",
    )
    client = APIClient()
    client.force_authenticate(user=admin)
    return client


@pytest.mark.django_db
def test_timeout_mode_caps_sleep_and_delivers():
    FaultConfig.objects.create(active=True, mode="timeout", delay_seconds=120.0)

    mock_resp = MagicMock(status_code=200)
    mock_resp.raise_for_status.return_value = None

    with (
        patch("apps.delivery.tasks.time.sleep") as mock_sleep,
        patch("apps.delivery.tasks.requests.post", return_value=mock_resp) as mock_post,
    ):
        result = deliver_lab_webhook.apply(
            kwargs={
                "event_id": "evt-timeout-1",
                "payload": {"order_external_id": "ord-1", "status": "COMPLETED"},
                "correlation_id": "req-1",
            }
        ).get()

    assert result["status"] == "delivered"
    mock_sleep.assert_called_once()
    assert mock_sleep.call_args[0][0] <= 2.5
    mock_post.assert_called_once()


@pytest.mark.django_db
def test_replay_success_marks_replayed_and_sets_timestamp():
    dlq = DeadLetterEvent.objects.create(
        event_id="evt-replay-ok",
        target_url="http://medslot_api:8000/api/v1/webhooks/lab-results/",
        payload={"order_external_id": "ord-2", "status": "COMPLETED"},
        headers={"X-Request-ID": "corr-2"},
        last_error="503 Service Unavailable",
        attempts=6,
        status="REPLAYING",
    )

    mock_resp = MagicMock(status_code=200)
    mock_resp.raise_for_status.return_value = None

    with patch("apps.delivery.tasks.requests.post", return_value=mock_resp):
        result = deliver_lab_webhook.apply(
            kwargs={
                "event_id": dlq.event_id,
                "payload": dlq.payload,
                "correlation_id": "corr-2",
                "force_dlq_id": dlq.pk,
            }
        ).get()

    dlq.refresh_from_db()
    assert result["status"] == "delivered"
    assert dlq.status == "REPLAYED"
    assert dlq.replayed_at is not None


@pytest.mark.django_db
def test_dlq_pending_alert_counts_stale_events():
    now = timezone.now()
    fresh = DeadLetterEvent.objects.create(
        event_id="evt-fresh",
        target_url="http://medslot_api:8000/api/v1/webhooks/lab-results/",
        payload={},
        last_error="timeout",
        status="PENDING",
    )
    stale = DeadLetterEvent.objects.create(
        event_id="evt-stale",
        target_url="http://medslot_api:8000/api/v1/webhooks/lab-results/",
        payload={},
        last_error="500",
        status="PENDING",
    )
    DeadLetterEvent.objects.filter(pk=fresh.pk).update(
        created_at=now - timedelta(minutes=2)
    )
    DeadLetterEvent.objects.filter(pk=stale.pk).update(
        created_at=now - timedelta(minutes=30)
    )

    stats = check_dlq_pending_alert(stale_minutes=15)
    assert stats == {"pending": 2, "stale": 1}


@pytest.mark.django_db
def test_dlq_api_filter_stats_and_replay_conflict(admin_client):
    pending = DeadLetterEvent.objects.create(
        event_id="evt-pending",
        target_url="http://medslot_api:8000/api/v1/webhooks/lab-results/",
        payload={"order_external_id": "ord-10"},
        headers={"X-Request-ID": "req-10"},
        last_error="503",
        status="PENDING",
    )
    replaying = DeadLetterEvent.objects.create(
        event_id="evt-replaying",
        target_url="http://medslot_api:8000/api/v1/webhooks/lab-results/",
        payload={"order_external_id": "ord-11"},
        headers={"X-Request-ID": "req-11"},
        last_error="503",
        status="REPLAYING",
    )

    stats_url = reverse("delivery:dlq-stats")
    stats_resp = admin_client.get(stats_url)
    assert stats_resp.status_code == 200
    assert stats_resp.data["pending"] == 1

    list_url = reverse("delivery:dlq-list")
    filtered_resp = admin_client.get(
        list_url, {"status": "PENDING", "event_id": "evt-pending"}
    )
    assert filtered_resp.status_code == 200
    results = filtered_resp.data.get("results", filtered_resp.data)
    assert len(results) == 1
    assert results[0]["event_id"] == pending.event_id

    conflict_url = reverse("delivery:dlq-replay", args=[replaying.pk])
    with patch("apps.delivery.views.deliver_lab_webhook.apply_async") as mock_async:
        conflict_resp = admin_client.post(conflict_url)

    assert conflict_resp.status_code == 409
    mock_async.assert_not_called()


@pytest.mark.django_db
def test_worker_retry_then_dlq_on_503():
    FaultConfig.objects.create(active=True, mode="503", delay_seconds=0.0)

    with patch(
        "apps.delivery.tasks.requests.post", side_effect=requests.HTTPError("503")
    ):
        # Викликаємо напряму з retries == max_retries, щоб перевірити запис у DLQ без нескінченного циклу
        task = deliver_lab_webhook
        task.push_request(retries=task.max_retries)
        try:
            result = task.run(
                event_id="evt-503-dlq",
                payload={"order_external_id": "ord-503"},
                correlation_id="corr-503",
            )
        finally:
            task.pop_request()

    assert result["status"] == "dlq"
    dlq = DeadLetterEvent.objects.get(event_id="evt-503-dlq")
    assert dlq.status == "PENDING"
    assert dlq.attempts == task.max_retries + 1
