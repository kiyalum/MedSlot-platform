import pytest
from django.urls import reverse

from apps.bookings.models import AuditLog, Booking


@pytest.mark.django_db
def test_patient_can_cancel_own_booking_and_free_slot(
    api_client, patient_user, slot_fixture
):
    api_client.force_authenticate(user=patient_user)
    create_url = reverse("bookings:booking-list")
    create_resp = api_client.post(
        create_url,
        {
            "doctor": slot_fixture.doctor_id,
            "procedure": slot_fixture.procedure_id,
            "slot": slot_fixture.pk,
        },
        format="json",
    )
    assert create_resp.status_code == 201
    booking_id = create_resp.data["id"]

    slot_fixture.refresh_from_db()
    assert slot_fixture.is_booked is True

    cancel_url = reverse("bookings:booking-cancel", args=[booking_id])
    cancel_resp = api_client.post(cancel_url, format="json")
    assert cancel_resp.status_code == 200
    assert cancel_resp.data["status"] == Booking.Status.CANCELLED

    slot_fixture.refresh_from_db()
    assert slot_fixture.is_booked is False
    assert AuditLog.objects.filter(
        object_type="Booking",
        object_id=str(booking_id),
        action="bookings.cancel",
    ).exists()


@pytest.mark.django_db
def test_patient_cannot_create_booking_with_confirmed_status(
    api_client, patient_user, slot_fixture
):
    api_client.force_authenticate(user=patient_user)
    url = reverse("bookings:booking-list")
    resp = api_client.post(
        url,
        {
            "doctor": slot_fixture.doctor_id,
            "procedure": slot_fixture.procedure_id,
            "slot": slot_fixture.pk,
            "status": Booking.Status.CONFIRMED,
        },
        format="json",
    )
    assert resp.status_code == 400
