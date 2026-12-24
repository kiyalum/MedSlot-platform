from types import SimpleNamespace

import pytest
from django.core.exceptions import PermissionDenied

from apps.bookings.mixins import AuditLogMixin, BaseScopedQuerysetMixin
from apps.bookings.models import AuditLog


class _DummyQS:
    def __init__(self, items):
        self.items = items

    def none(self):
        return []

    def filter(self, **kwargs):
        return (self.items, kwargs)


class _DummyBase:
    def __init__(self, qs):
        self._qs = qs

    def get_queryset(self):
        return self._qs


class _ScopedView(BaseScopedQuerysetMixin, _DummyBase):
    def __init__(self, qs, user):
        super().__init__(qs)
        self.request = SimpleNamespace(user=user)


def test_scoped_queryset_roles(patient_user, doctor_user, lab_admin_user):
    base_qs = _DummyQS(["b1", "b2"])
    anon = SimpleNamespace(is_authenticated=False, role="Patient", is_superuser=False)

    assert _ScopedView(base_qs, anon).get_queryset() == []
    assert _ScopedView(base_qs, lab_admin_user).get_queryset() is base_qs
    assert _ScopedView(base_qs, doctor_user).get_queryset() == (
        ["b1", "b2"],
        {"doctor": doctor_user},
    )
    assert _ScopedView(base_qs, patient_user).get_queryset() == (
        ["b1", "b2"],
        {"patient": patient_user},
    )

    bad_user = SimpleNamespace(
        is_authenticated=True, role="Unknown", is_superuser=False
    )
    with pytest.raises(PermissionDenied):
        _ScopedView(base_qs, bad_user).get_queryset()


@pytest.mark.django_db
def test_audit_log_mixin_create_and_update(doctor_user):
    class _AuditView(AuditLogMixin):
        audit_action_prefix = "bookings"

        def __init__(self, request):
            self.request = request

    req = SimpleNamespace(user=doctor_user, request_id="corr-99")
    view = _AuditView(req)
    obj = SimpleNamespace(pk=7, __class__=SimpleNamespace(__name__="Booking"))

    serializer = SimpleNamespace(save=lambda: obj)
    view.perform_create(serializer)
    view.perform_update(serializer)

    logs = list(AuditLog.objects.order_by("id"))
    assert len(logs) == 2
    assert logs[0].action == "bookings.create"
    assert logs[0].actor == doctor_user
    assert logs[0].correlation_id == "corr-99"
    assert logs[1].action == "bookings.update"
    assert logs[1].object_id == "7"
