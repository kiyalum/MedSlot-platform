from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.catalog.views import ProcedureViewSet, TimeSlotViewSet
from apps.catalog.views_ui import catalog_list_view

app_name = "catalog"

router = DefaultRouter()
router.register("procedures", ProcedureViewSet, basename="procedure")
router.register("slots", TimeSlotViewSet, basename="timeslot")

urlpatterns = [
    path("", include(router.urls)),
    path("ui/", catalog_list_view, name="ui_list")
]
