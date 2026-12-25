from types import SimpleNamespace

from apps.accounts.permissions import BookingObjectPermission, LabResultPermission


def _req(user, method="GET"):
    return SimpleNamespace(user=user, method=method)


class TestBookingObjectPermission:
    def test_lab_admin_and_superuser_allowed(
        self, lab_admin_user, patient_user, doctor_user
    ):
        perm = BookingObjectPermission()
        obj = SimpleNamespace(patient_id=patient_user.id, doctor_id=doctor_user.id)

        assert (
            perm.has_object_permission(_req(lab_admin_user, "DELETE"), None, obj)
            is True
        )
        superuser = SimpleNamespace(
            id=999, role="Patient", is_superuser=True, is_authenticated=True
        )
        assert perm.has_object_permission(_req(superuser, "POST"), None, obj) is True

    def test_patient_and_doctor_safe_methods_only(self, patient_user, doctor_user):
        perm = BookingObjectPermission()
        obj = SimpleNamespace(patient_id=patient_user.id, doctor_id=doctor_user.id)

        assert perm.has_object_permission(_req(patient_user, "GET"), None, obj) is True
        assert perm.has_object_permission(_req(doctor_user, "GET"), None, obj) is True
        assert (
            perm.has_object_permission(_req(patient_user, "PATCH"), None, obj) is False
        )

    def test_stranger_denied(self, patient_user, doctor_user, other_doctor_user):
        perm = BookingObjectPermission()
        obj = SimpleNamespace(patient_id=patient_user.id, doctor_id=doctor_user.id)

        assert (
            perm.has_object_permission(_req(other_doctor_user, "GET"), None, obj)
            is False
        )


class TestLabResultPermission:
    def test_has_permission_roles(self, patient_user, doctor_user, lab_admin_user):
        perm = LabResultPermission()
        anon = SimpleNamespace(
            is_authenticated=False, role="Patient", is_superuser=False
        )

        assert perm.has_permission(_req(anon, "GET"), None) is False
        assert perm.has_permission(_req(patient_user, "GET"), None) is True
        assert perm.has_permission(_req(patient_user, "POST"), None) is False
        assert perm.has_permission(_req(doctor_user, "POST"), None) is True
        assert perm.has_permission(_req(lab_admin_user, "PUT"), None) is True

    def test_has_object_permission_doctor_write_and_read(
        self, patient_user, doctor_user, other_doctor_user
    ):
        perm = LabResultPermission()
        obj = SimpleNamespace(
            order=SimpleNamespace(
                booking=SimpleNamespace(
                    patient_id=patient_user.id, doctor_id=doctor_user.id
                )
            )
        )

        assert perm.has_object_permission(_req(doctor_user, "PATCH"), None, obj) is True
        assert (
            perm.has_object_permission(_req(other_doctor_user, "PATCH"), None, obj)
            is False
        )
        assert perm.has_object_permission(_req(patient_user, "GET"), None, obj) is True
