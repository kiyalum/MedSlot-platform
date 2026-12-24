from django.db import models


class LabOrder(models.Model):
    external_id = models.CharField(max_length=64, unique=True)
    patient_ref = models.CharField(max_length=64, blank=True)
    procedure_code = models.CharField(max_length=32, blank=True)
    status = models.CharField(max_length=24, default="RECEIVED")
    created_at = models.DateTimeField(auto_now_add=True)
