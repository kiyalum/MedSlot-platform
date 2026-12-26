from rest_framework.permissions import SAFE_METHODS, BasePermission


class BookingObjectPermission(BasePermission):
    def has_object_permission(self, request, view, obj):
        user = getattr(request, "user", None)
        if not user or getattr(user, "is_authenticated", False) is False:
            return False

        if getattr(user, "role", None) == "LabAdmin" or getattr(
            user, "is_superuser", False
        ):
            return True

        if request.method in SAFE_METHODS:
            return obj.patient_id == user.id or obj.doctor_id == user.id

        if getattr(view, "action", None) == "cancel":
            return obj.patient_id == user.id

        return False


class LabResultPermission(BasePermission):
    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return request.user.is_authenticated
        return request.user.role in ("Doctor", "LabAdmin")

    def has_object_permission(self, request, view, obj):
        user = request.user
        if user.role == "LabAdmin" or user.is_superuser:
            return True
        if request.method in SAFE_METHODS:
            return (
                obj.order.booking.patient_id == user.id
                or obj.order.booking.doctor_id == user.id
            )
        return user.role == "Doctor" and obj.order.booking.doctor_id == user.id
