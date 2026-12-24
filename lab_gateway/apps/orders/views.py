import uuid

from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.delivery.models import DeadLetterEvent, FaultConfig
from apps.delivery.tasks import deliver_lab_webhook


class OrderIntakeView(APIView):
    def post(self, request):
        event_id = str(uuid.uuid4())
        corr_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
        payload = {
            "event_id": event_id,
            "order_external_id": request.data["order_external_id"],
            "status": request.data.get("status", "READY"),
            "summary": request.data.get("summary", "Generated lab report"),
        }
        deliver_lab_webhook.delay(event_id, payload, correlation_id=corr_id)
        return Response(
            {"queued": True, "event_id": event_id, "correlation_id": corr_id},
            status=status.HTTP_202_ACCEPTED,
        )


class FaultConfigView(APIView):
    def post(self, request):
        cfg = FaultConfig.objects.create(
            active=request.data.get("active", True),
            mode=request.data.get("mode", "ok"),
            delay_seconds=request.data.get("delay_seconds", 0.0),
        )
        return Response(
            {"id": cfg.id, "active": cfg.active, "mode": cfg.mode},
            status=status.HTTP_201_CREATED,
        )


class DeadLetterReplayView(APIView):
    def post(self, request, pk: int):
        dlq = get_object_or_404(DeadLetterEvent, pk=pk)
        corr_id = request.headers.get(
            "X-Request-ID", dlq.headers.get("X-Request-ID", "")
        )
        deliver_lab_webhook.delay(
            dlq.event_id, dlq.payload, correlation_id=corr_id, force_dlq_id=dlq.id
        )
        return Response(
            {"replayed": True, "event_id": dlq.event_id},
            status=status.HTTP_202_ACCEPTED,
        )
