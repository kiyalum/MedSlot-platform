import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "Lab_Gateway.settings")

app = Celery("Lab_Gateway")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
