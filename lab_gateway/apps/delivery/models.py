from django.db import models


class FaultConfig(models.Model):
    MODES = (
        ("ok", "OK"),
        ("500", "HTTP 500"),
        ("503", "HTTP 503"),
        ("timeout", "Timeout"),
        ("duplicate", "Duplicate event_id"),
        ("bad_signature", "Invalid HMAC signature"),
    )
    active = models.BooleanField(default=True)
    mode = models.CharField(max_length=20, choices=MODES, default="ok")
    delay_seconds = models.FloatField(default=0.0)
    updated_at = models.DateTimeField(auto_now=True)


class DeadLetterEvent(models.Model):
    STATUSES = (
        ("PENDING", "Pending"),
        ("REPLAYING", "Replaying"),
        ("REPLAYED", "Replayed"),
    )
    event_id = models.CharField(max_length=128, unique=True)
    target_url = models.URLField()
    payload = models.JSONField()
    headers = models.JSONField(default=dict)
    last_error = models.TextField()
    attempts = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=16, choices=STATUSES, default="PENDING")
    created_at = models.DateTimeField(auto_now_add=True)
    replayed_at = models.DateTimeField(null=True, blank=True)
