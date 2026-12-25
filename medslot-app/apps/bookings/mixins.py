from django.core.exceptions import PermissionDenied

from apps.bookings.models import AuditLog


class BaseScopedQuerysetMixin:
    doctor_lookup = "doctor"
    patient_lookup = "patient"

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if not user.is_authenticated:
            return qs.none()
        if user.role == "LabAdmin" or user.is_superuser:
            return qs
        if user.role == "Doctor":
            return qs.filter(**{self.doctor_lookup: user})
        if user.role == "Patient":
            return qs.filter(**{self.patient_lookup: user})
        raise PermissionDenied("Unsupported role.")


class LabResultScopedQuerysetMixin(BaseScopedQuerysetMixin):
    doctor_lookup = "order__booking__doctor"
    patient_lookup = "order__booking__patient"


class AuditLogMixin:
    audit_action_prefix = "api"

    def _write_audit(self, instance, action: str):
        AuditLog.objects.create(
            actor=self.request.user if self.request.user.is_authenticated else None,
            action=f"{self.audit_action_prefix}.{action}",
            object_type=instance.__class__.__name__,
            object_id=str(instance.pk),
            correlation_id=getattr(self.request, "request_id", ""),
        )

    def perform_create(self, serializer):
        instance = serializer.save()
        self._write_audit(instance, "create")

    def perform_update(self, serializer):
        instance = serializer.save()
        self._write_audit(instance, "update")

    def perform_destroy(self, instance):
        object_id = str(instance.pk)
        object_type = instance.__class__.__name__
        instance.delete()
        AuditLog.objects.create(
            actor=self.request.user if self.request.user.is_authenticated else None,
            action=f"{self.audit_action_prefix}.delete",
            object_type=object_type,
            object_id=object_id,
            correlation_id=getattr(self.request, "request_id", ""),
        )
