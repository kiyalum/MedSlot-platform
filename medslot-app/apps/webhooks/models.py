from django.db import models


class WebhookEvent(models.Model):
    event_id = models.CharField(max_length=128, unique=True)
    payload_hash = models.CharField(max_length=64)
    processed = models.BooleanField(default=False)
    received_at = models.DateTimeField(auto_now_add=True)
