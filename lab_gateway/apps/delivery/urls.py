from rest_framework.routers import DefaultRouter

from .views import DeadLetterEventViewSet

router = DefaultRouter()
router.register(r"dlq", DeadLetterEventViewSet, basename="dlq")

urlpatterns = router.urls
