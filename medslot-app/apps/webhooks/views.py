import hashlib
import hmac
import json
import time

from django.conf import settings
from django.db import IntegrityError, transaction
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.bookings.models import AuditLog, LabResult, Order

from .models import WebhookEvent


class IdempotentWebhookView(APIView):
    authentication_classes = ()
    permission_classes = (AllowAny,)
    max_skew_seconds = 300

    def _verify_signature(
        self, raw_body: bytes, signature_header: str, timestamp_header: str
    ) -> tuple[bool, str]:
        if not timestamp_header or not signature_header:
            return False, "missing_headers"
        try:
            ts = int(timestamp_header)
        except ValueError:
            return False, "invalid_timestamp"

        if abs(time.time() - ts) > self.max_skew_seconds:
            return False, "expired_timestamp"

        signed_payload = f"{ts}.".encode() + raw_body
        expected = hmac.new(
            settings.WEBHOOK_HMAC_SECRET.encode("utf-8"),
            signed_payload,
            hashlib.sha256,
        ).hexdigest()

        provided = signature_header.removeprefix("sha256=")
        if not hmac.compare_digest(expected, provided):
            return False, "invalid_signature"
        return True, "ok"

    def post(self, request, *args, **kwargs):
        raw_body = request.body
        sig = request.headers.get("X-Signature-256", "")
        ts = request.headers.get("X-Timestamp", "")
        ok, reason = self._verify_signature(raw_body, sig, ts)
        correlation_id = getattr(request, "request_id", "") or request.headers.get(
            "X-Request-ID", ""
        )

        if not ok:
            return Response(
                {
                    "detail": f"Webhook rejected: {reason}",
                    "correlation_id": correlation_id,
                },
                status=status.HTTP_401_UNAUTHORIZED,
            )

        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return Response(
                {"detail": "Invalid JSON payload", "correlation_id": correlation_id},
                status=status.HTTP_400_BAD_REQUEST,
            )

        event_id = request.headers.get("Idempotency-Key") or payload.get("event_id")
        order_external_id = payload.get("order_external_id")
        if not event_id or not order_external_id:
            return Response(
                {
                    "detail": "event_id/Idempotency-Key and order_external_id required",
                    "correlation_id": correlation_id,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            with transaction.atomic():
                event = WebhookEvent.objects.create(
                    event_id=event_id,
                    payload_hash=hashlib.sha256(raw_body).hexdigest(),
                )
                order = Order.objects.select_for_update().get(
                    external_id=order_external_id
                )
                result, created = LabResult.objects.get_or_create(
                    order=order,
                    defaults={
                        "status": payload.get("status", "READY"),
                        "summary": payload.get("summary", ""),
                        "raw_payload": payload,
                    },
                )
                if not created:
                    result.status = payload.get("status", result.status)
                    result.summary = payload.get("summary", result.summary)
                    result.raw_payload = payload
                    result.save(
                        update_fields=["status", "summary", "raw_payload", "updated_at"]
                    )

                order.status = Order.Status.COMPLETED
                order.save(update_fields=["status"])

                AuditLog.objects.create(
                    actor=None,
                    action="webhook.lab_result_processed",
                    object_type="LabResult",
                    object_id=str(result.pk),
                    correlation_id=correlation_id,
                )
                event.processed = True
                event.save(update_fields=["processed"])
        except Order.DoesNotExist:
            return Response(
                {"detail": "Order not found", "correlation_id": correlation_id},
                status=status.HTTP_404_NOT_FOUND,
            )
        except IntegrityError:
            return Response(
                {
                    "status": "duplicate_ignored",
                    "event_id": event_id,
                    "correlation_id": correlation_id,
                },
                status=status.HTTP_200_OK,
            )

        return Response(
            {
                "status": "accepted",
                "event_id": event_id,
                "correlation_id": correlation_id,
            },
            status=status.HTTP_202_ACCEPTED,
        )
