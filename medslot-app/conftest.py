import hashlib
import hmac
import uuid
import pytest
from datetime import timedelta

from django.urls import reverse
from django.utils import timezone
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from apps.bookings.models import Booking, Order
from apps.catalog.models import Procedure, TimeSlot

User = get_user_model()


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def patient_user(db):
    return User.objects.create_user(
        username="patient1", password="secret", role=User.Role.PATIENT
    )


@pytest.fixture
def doctor_user(db):
    return User.objects.create_user(
        username="doctor1", password="secret", role=User.Role.DOCTOR
    )


@pytest.fixture
def other_doctor_user(db):
    return User.objects.create_user(
        username="doctor2", password="secret", role=User.Role.DOCTOR
    )


@pytest.fixture
def lab_admin_user(db):
    return User.objects.create_user(
        username="admin1", password="secret", role=User.Role.LAB_ADMIN
    )


@pytest.fixture(autouse=True)
def webhook_secret(settings):
    settings.WEBHOOK_HMAC_SECRET = "medslot-test-secret"


def sign_webhook_body(raw_body: bytes, secret: str, ts: int) -> str:
    digest = hmac.new(
        secret.encode("utf-8"),
        f"{ts}.".encode("utf-8") + raw_body,
        hashlib.sha256,
    ).hexdigest()
    return f"sha256={digest}"


@pytest.fixture
def webhook_url() -> str:
    return reverse("webhooks:lab-result-webhook")


@pytest.fixture
def procedure(db) -> Procedure:
    return Procedure.objects.create(
        code=f"LAB-{uuid.uuid4().hex[:6]}",
        name="CBC",
        duration_minutes=15,
    )


@pytest.fixture
def slot_fixture(db, doctor_user, procedure) -> TimeSlot:
    start = timezone.now().replace(
        hour=10, minute=0, second=0, microsecond=0
    ) + timedelta(days=1)
    return TimeSlot.objects.create(
        procedure=procedure,
        doctor=doctor_user,
        start_at=start,
        end_at=start + timedelta(minutes=15),
    )


@pytest.fixture
def order_fixture(db, patient_user, doctor_user, procedure, slot_fixture) -> Order:
    booking = Booking.objects.create(
        patient=patient_user,
        doctor=doctor_user,
        procedure=procedure,
        slot=slot_fixture,
    )
    return Order.objects.create(
        booking=booking,
        external_id=f"ORD-{uuid.uuid4().hex[:8]}",
    )


@pytest.fixture(autouse=True)
def use_locmem_cache_in_tests(settings):
    settings.CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "medslot-pytest-cache",
        }
    }
