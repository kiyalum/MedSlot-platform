import pytest
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone
from datetime import timedelta

from apps.bookings.models import Booking
from apps.catalog.cache import get_slots_version


@pytest.mark.django_db
def test_cache_not_bumped_on_rolled_back_transaction(
    patient_user, procedure, slot_fixture, django_capture_on_commit_callbacks
):
    cache.clear()
    day_str = timezone.localtime(slot_fixture.start_at).strftime("%Y-%m-%d")
    initial_version = get_slots_version(procedure.id, day_str)

    with django_capture_on_commit_callbacks(execute=True) as callbacks:
        with pytest.raises(RuntimeError):
            with transaction.atomic():
                Booking.objects.create(
                    patient=patient_user,
                    doctor=slot_fixture.doctor,
                    procedure=procedure,
                    slot=slot_fixture,
                )
                raise RuntimeError("force rollback")

    assert callbacks == []
    assert get_slots_version(procedure.id, day_str) == initial_version


@pytest.mark.django_db
def test_cache_bumps_on_booking_create_and_slot_move(
    patient_user, procedure, slot_fixture, django_capture_on_commit_callbacks
):
    cache.clear()

    day1 = slot_fixture.start_at
    day2 = day1 + timedelta(days=1)
    d1_str = timezone.localtime(day1).strftime("%Y-%m-%d")
    d2_str = timezone.localtime(day2).strftime("%Y-%m-%d")

    v1_d1 = get_slots_version(procedure.id, d1_str)
    v1_d2 = get_slots_version(procedure.id, d2_str)

    with django_capture_on_commit_callbacks(execute=True) as callbacks:
        booking = Booking.objects.create(
            patient=patient_user,
            doctor=slot_fixture.doctor,
            procedure=procedure,
            slot=slot_fixture,
        )
    assert len(callbacks) == 1, f"Expected 1 on_commit callback, got {len(callbacks)}"
    assert get_slots_version(procedure.id, d1_str) > v1_d1

    v2_d1 = get_slots_version(procedure.id, d1_str)
    with django_capture_on_commit_callbacks(execute=True):
        slot_fixture.start_at = day2
        slot_fixture.end_at = day2 + timedelta(minutes=15)
        slot_fixture.save()

    assert get_slots_version(procedure.id, d1_str) > v2_d1
    assert get_slots_version(procedure.id, d2_str) > v1_d2

    v3_d2 = get_slots_version(procedure.id, d2_str)
    with django_capture_on_commit_callbacks(execute=True):
        booking.delete()
    assert get_slots_version(procedure.id, d2_str) > v3_d2
