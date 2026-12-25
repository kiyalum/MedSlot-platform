from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.bookings.views import BookingViewSet, LabResultViewSet

app_name = "bookings"

router = DefaultRouter()
router.register("bookings", BookingViewSet, basename="booking")
router.register("lab-results", LabResultViewSet, basename="labresult")

urlpatterns = [
    path("", include(router.urls)),
]
