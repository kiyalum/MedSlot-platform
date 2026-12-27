from django.urls import path

from . import views_ui

urlpatterns = [
    path("", views_ui.dashboard_view, name="dashboard"),
    path("fault-config/", views_ui.update_fault_config_view, name="update_fault_config"),
    path("test-delivery/", views_ui.trigger_test_delivery_view, name="test_delivery"),
    path("dlq/", views_ui.dlq_list_view, name="dlq_list"),
    path("dlq/<int:pk>/replay/", views_ui.dlq_replay_view, name="dlq_replay"),
]