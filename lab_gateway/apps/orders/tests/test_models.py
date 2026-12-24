import pytest
from django.db import IntegrityError

from apps.orders.models import LabOrder


@pytest.mark.django_db
class TestLabOrderModel:
    def test_create_lab_order_defaults(self):
        order = LabOrder.objects.create(external_id="ORD-100")
        assert order.status == "RECEIVED"
        assert order.patient_ref == ""
        assert order.procedure_code == ""
        assert order.created_at is not None

    def test_external_id_is_unique(self):
        LabOrder.objects.create(external_id="ORD-DUP")
        with pytest.raises(IntegrityError):
            LabOrder.objects.create(external_id="ORD-DUP")
