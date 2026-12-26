import pytest
from django.core.cache import cache
from django.urls import reverse
from django.utils import timezone


@pytest.mark.django_db
def test_slots_requires_auth_401(api_client):
    url = reverse("catalog:timeslot-list")
    assert api_client.get(url).status_code == 401


@pytest.mark.django_db
def test_patient_cannot_create_slot_403(
    api_client, patient_user, procedure, doctor_user
):
    api_client.force_authenticate(user=patient_user)
    url = reverse("catalog:timeslot-list")
    start = timezone.now() + timezone.timedelta(days=2)
    resp = api_client.post(
        url,
        {
            "procedure": procedure.id,
            "doctor": doctor_user.id,
            "start_at": start.isoformat(),
            "end_at": (start + timezone.timedelta(minutes=15)).isoformat(),
        },
        format="json",
    )
    assert resp.status_code == 403


@pytest.mark.django_db
def test_available_slots_400_on_bad_date_and_updates_after_booking(
    api_client, patient_user, slot_fixture, django_capture_on_commit_callbacks
):
    cache.clear()
    api_client.force_authenticate(user=patient_user)
    url = reverse("catalog:timeslot-available")

    bad_resp = api_client.get(
        url, {"procedure": slot_fixture.procedure_id, "date": "bad"}
    )
    assert bad_resp.status_code == 400

    day_str = timezone.localtime(slot_fixture.start_at).strftime("%Y-%m-%d")
    before = api_client.get(
        url, {"procedure": slot_fixture.procedure_id, "date": day_str}
    )
    assert before.status_code == 200
    assert any(item["id"] == slot_fixture.id for item in before.data)

    with django_capture_on_commit_callbacks(execute=True):
        booking_resp = api_client.post(
            reverse("bookings:booking-list"),
            {
                "doctor": slot_fixture.doctor_id,
                "procedure": slot_fixture.procedure_id,
                "slot": slot_fixture.pk,
            },
            format="json",
        )
        assert booking_resp.status_code == 201

    after = api_client.get(
        url, {"procedure": slot_fixture.procedure_id, "date": day_str}
    )
    assert after.status_code == 200
    assert all(item["id"] != slot_fixture.id for item in after.data)
