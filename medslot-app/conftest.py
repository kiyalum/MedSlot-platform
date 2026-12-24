import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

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
