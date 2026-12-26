import pytest
from rest_framework.test import APIClient


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture(autouse=True)
def default_webhook_settings(settings):
    settings.WEBHOOK_HMAC_SECRET = "test-hmac-secret"
    settings.SERVICE_JWT_TOKEN = "test-service-jwt"
    settings.MEDSLOT_WEBHOOK_URL = "http://medslot.local/webhooks/lab"


@pytest.fixture(autouse=True)
def allow_test_api_access(settings):
    settings.REST_FRAMEWORK = {
        **settings.REST_FRAMEWORK,
        "DEFAULT_AUTHENTICATION_CLASSES": (),
        "DEFAULT_PERMISSION_CLASSES": ("rest_framework.permissions.AllowAny",),
    }
