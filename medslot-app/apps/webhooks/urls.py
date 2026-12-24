from django.urls import path

from .views import IdempotentWebhookView

app_name = "webhooks"

urlpatterns = [
    path("lab-results/", IdempotentWebhookView.as_view(), name="lab-result-webhook"),
]
