from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.bookings.views import BookingViewSet, LabResultViewSet
from apps.bookings.views_ui import (
    booking_cancel_view,
    booking_create_view,
    booking_list_view,
    order_detail_view,
)

app_name = "bookings"

router = DefaultRouter()
router.register("bookings", BookingViewSet, basename="booking")
router.register("lab-results", LabResultViewSet, basename="labresult")

urlpatterns = [
    path("", include(router.urls)),
    path("ui/", booking_list_view, name="list"),
    path("ui/new/", booking_create_view, name="create"),
    path("ui/new/slot/<int:slot_id>/", booking_create_view, name="create_from_slot"),
    path("ui/<int:pk>/cancel/", booking_cancel_view, name="cancel"),
    path("ui/<int:pk>/lab-order/", order_detail_view, name="order_detail"),
]
