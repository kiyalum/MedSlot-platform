from django.db import transaction
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.permissions import BookingObjectPermission, LabResultPermission
from apps.bookings.mixins import (
    AuditLogMixin,
    BaseScopedQuerysetMixin,
    LabResultScopedQuerysetMixin,
)
from apps.bookings.models import Booking, LabResult
from apps.bookings.serializers import BookingSerializer, LabResultSerializer


class BookingViewSet(BaseScopedQuerysetMixin, AuditLogMixin, viewsets.ModelViewSet):
    queryset = Booking.objects.select_related(
        "patient", "doctor", "procedure", "slot", "order"
    )
    serializer_class = BookingSerializer
    permission_classes = (IsAuthenticated, BookingObjectPermission)
    audit_action_prefix = "bookings"

    @action(detail=True, methods=["post"], url_path="cancel")
    def cancel(self, request, pk=None):
        booking = self.get_object()

        with transaction.atomic():
            locked_booking = (
                Booking.objects.select_for_update()
                .select_related("slot")
                .get(pk=booking.pk)
            )
            if locked_booking.status == Booking.Status.CANCELLED:
                return Response(
                    {"detail": "Booking is already cancelled."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            locked_booking.status = Booking.Status.CANCELLED
            locked_booking.save(update_fields=["status"])

            slot = locked_booking.slot
            if slot.is_booked:
                slot.is_booked = False
                slot.save(update_fields=["is_booked"])

            self._write_audit(locked_booking, "cancel")

        serializer = self.get_serializer(locked_booking)
        return Response(serializer.data, status=status.HTTP_200_OK)


class LabResultViewSet(
    LabResultScopedQuerysetMixin, AuditLogMixin, viewsets.ModelViewSet
):
    queryset = LabResult.objects.select_related(
        "order", "order__booking", "order__booking__doctor", "order__booking__patient"
    )
    serializer_class = LabResultSerializer
    permission_classes = (IsAuthenticated, LabResultPermission)
    audit_action_prefix = "lab_results"
