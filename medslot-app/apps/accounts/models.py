from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils.translation import gettext_lazy as _


class User(AbstractUser):
    class Role(models.TextChoices):
        PATIENT = "Patient", _("Patient")
        DOCTOR = "Doctor", _("Doctor")
        LAB_ADMIN = "LabAdmin", _("Lab Admin")

    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.PATIENT,
        verbose_name=_("Role"),
    )
