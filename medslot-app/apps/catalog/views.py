from django.utils.dateparse import parse_date
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import SAFE_METHODS, BasePermission, IsAuthenticated
from rest_framework.response import Response

from apps.catalog.cache import get_cached_slots
from apps.catalog.models import Procedure, TimeSlot
from apps.catalog.serializers import ProcedureSerializer, TimeSlotSerializer


class ProcedureViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Procedure.objects.filter(is_active=True)
    serializer_class = ProcedureSerializer
    permission_classes = (IsAuthenticated,)


class TimeSlotPermission(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if request.method in SAFE_METHODS:
            return True
        return (
            getattr(user, "role", None) in ("Doctor", "LabAdmin") or user.is_superuser
        )

    def has_object_permission(self, request, view, obj):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if getattr(user, "role", None) == "LabAdmin" or user.is_superuser:
            return True
        if request.method in SAFE_METHODS:
            return True
        return getattr(user, "role", None) == "Doctor" and obj.doctor_id == user.id


class TimeSlotViewSet(viewsets.ModelViewSet):
    queryset = TimeSlot.objects.select_related("procedure", "doctor")
    serializer_class = TimeSlotSerializer
    permission_classes = (IsAuthenticated, TimeSlotPermission)

    def perform_create(self, serializer):
        user = self.request.user
        if getattr(user, "role", None) == "Doctor" and not user.is_superuser:
            serializer.save(doctor=user)
            return
        serializer.save()

    @action(detail=False, methods=["get"], url_path="available")
    def available(self, request):
        procedure_raw = request.query_params.get("procedure")
        date_str = request.query_params.get("date")
        if not procedure_raw or not date_str or parse_date(date_str) is None:
            return Response(
                {"detail": "procedure and valid YYYY-MM-DD date are required."},
                status=400,
            )

        try:
            procedure_id = int(procedure_raw)
        except (ValueError, TypeError):
            return Response(
                {"detail": "procedure must be an integer."},
                status=400,
            )

        accept_lang = request.META.get("HTTP_ACCEPT_LANGUAGE", "uk")
        lang = (accept_lang.split(",")[0].split("-")[0] or "uk").lower()[:2]

        def _loader():
            qs = TimeSlot.objects.filter(
                procedure_id=procedure_id,
                start_at__date=date_str,
                is_booked=False,
            ).values("id", "doctor_id", "start_at", "end_at")
            return list(qs)

        data = get_cached_slots(procedure_id, date_str, lang, _loader)
        return Response(data)
