from django.core.exceptions import PermissionDenied

from apps.bookings.models import AuditLog


class BaseScopedQuerysetMixin:
    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if not user.is_authenticated:
            return qs.none()
        if user.role == "LabAdmin" or user.is_superuser:
            return qs
        if user.role == "Doctor":
            return qs.filter(doctor=user)
        if user.role == "Patient":
            return qs.filter(patient=user)
        raise PermissionDenied("Unsupported role.")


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
