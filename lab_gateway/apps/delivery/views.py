from django.db import transaction
from django.db.models import Count
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAdminUser
from rest_framework.response import Response
from rest_framework.serializers import ModelSerializer

from .models import DeadLetterEvent
from .tasks import deliver_lab_webhook


class DeadLetterEventSerializer(ModelSerializer):
    class Meta:
        model = DeadLetterEvent
        fields = "__all__"


class DeadLetterEventViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = DeadLetterEvent.objects.order_by("-created_at")
    serializer_class = DeadLetterEventSerializer
    permission_classes = (IsAdminUser,)
    filter_backends = (DjangoFilterBackend,)
    filterset_fields = ("status", "event_id")

    @action(detail=False, methods=["get"])
    def stats(self, request):
        counts = dict(
            DeadLetterEvent.objects.values_list("status").annotate(total=Count("id"))
        )
        return Response(
            {
                "pending": counts.get("PENDING", 0),
                "replayed": counts.get("REPLAYED", 0),
            }
        )

    @action(detail=True, methods=["post"])
    def replay(self, request, pk=None):
        with transaction.atomic():
            dlq = DeadLetterEvent.objects.select_for_update().get(pk=pk)
            if dlq.status == "REPLAYING":
                return Response(
                    {"detail": "Event is already being replayed."},
                    status=status.HTTP_409_CONFLICT,
                )
            dlq.status = "REPLAYING"
            dlq.save(update_fields=["status"])

        corr_id = (dlq.headers or {}).get("X-Request-ID", "")
        deliver_lab_webhook.apply_async(
            kwargs={
                "event_id": dlq.event_id,
                "payload": dlq.payload,
                "correlation_id": corr_id,
                "force_dlq_id": dlq.pk,
            },
            queue="webhooks",
        )
        return Response(
            {"queued": True, "event_id": dlq.event_id}, status=status.HTTP_202_ACCEPTED
        )
