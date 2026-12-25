import pytest
from django.urls import reverse

from apps.bookings.models import AuditLog, Booking, LabResult


@pytest.mark.django_db
def test_bookings_requires_auth_401(api_client):
    url = reverse("bookings:booking-list")
    resp = api_client.get(url)
    assert resp.status_code == 401


@pytest.mark.django_db
def test_patient_cannot_access_other_patient_booking_403(
    api_client, patient_user, doctor_user, procedure, slot_fixture
):
    other_patient = patient_user.__class__.objects.create_user(
        username="patient2", password="secret", role=patient_user.role
    )
    booking = Booking.objects.create(
        patient=other_patient,
        doctor=doctor_user,
        procedure=procedure,
        slot=slot_fixture,
    )
    api_client.force_authenticate(user=patient_user)
    url = reverse("bookings:booking-detail", args=[booking.pk])
    resp = api_client.get(url)
    assert resp.status_code in (403, 404)


@pytest.mark.django_db
def test_patient_create_booking_201_writes_audit(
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
        },
        format="json",
    )
    assert resp.status_code == 201
    assert AuditLog.objects.filter(
        object_type="Booking", action__endswith="create"
    ).exists()


@pytest.mark.django_db
def test_doctor_cannot_edit_other_doctor_lab_result_403_or_404(
    api_client, doctor_user, other_doctor_user, order_fixture
):
    booking = order_fixture.booking
    booking.doctor = other_doctor_user
    booking.save(update_fields=["doctor"])

    lab_result = LabResult.objects.create(order=order_fixture, summary="Initial")
    api_client.force_authenticate(user=doctor_user)
    url = reverse("bookings:labresult-detail", args=[lab_result.pk])
    resp = api_client.patch(url, {"summary": "Hacked"}, format="json")
    assert resp.status_code in (403, 404)

    lab_result.refresh_from_db()
    assert lab_result.summary == "Initial"


@pytest.mark.django_db
def test_patient_cannot_edit_own_lab_result_403(
    api_client, patient_user, order_fixture
):
    lab_result = LabResult.objects.create(order=order_fixture, summary="Initial")
    api_client.force_authenticate(user=patient_user)
    url = reverse("bookings:labresult-detail", args=[lab_result.pk])

    resp = api_client.patch(url, {"summary": "Patient edit"}, format="json")
    assert resp.status_code == 403


@pytest.mark.django_db
def test_doctor_can_read_and_update_own_lab_result_200(
    api_client, doctor_user, order_fixture
):
    lab_result = LabResult.objects.create(order=order_fixture, summary="Initial")
    api_client.force_authenticate(user=doctor_user)
    url = reverse("bookings:labresult-detail", args=[lab_result.pk])

    assert api_client.get(url).status_code == 200
    resp_patch = api_client.patch(url, {"summary": "Reviewed OK"}, format="json")
    assert resp_patch.status_code == 200
    lab_result.refresh_from_db()
    assert lab_result.summary == "Reviewed OK"
