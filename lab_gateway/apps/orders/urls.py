from django.urls import path

from apps.orders.views import DeadLetterReplayView, FaultConfigView, OrderIntakeView

urlpatterns = [
    path("orders/", OrderIntakeView.as_view(), name="order-intake"),
    path("faults/", FaultConfigView.as_view(), name="fault-config"),
    path("dlq/<int:pk>/replay/", DeadLetterReplayView.as_view(), name="dlq-replay"),
]
