from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.catalog.views import ProcedureViewSet, TimeSlotViewSet

app_name = "catalog"

router = DefaultRouter()
router.register("procedures", ProcedureViewSet, basename="procedure")
router.register("slots", TimeSlotViewSet, basename="timeslot")

urlpatterns = [
    path("", include(router.urls)),
]
