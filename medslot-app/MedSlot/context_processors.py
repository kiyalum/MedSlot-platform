from django.conf import settings
from django.utils import translation


def trace_and_ui_context(request):
    request_id = getattr(request, "request_id", None) or request.headers.get(
        "X-Request-ID", ""
    )
    correlation_id = (
        request.headers.get("X-Correlation-ID")
        or request.GET.get("correlation_id")
        or request_id
    )
    lang = (translation.get_language() or "en").split("-")[0]
    return {
        "request_id": request_id,
        "correlation_id": correlation_id,
        "current_lang": lang,
        "SERVICE_NAME": getattr(settings, "SERVICE_NAME", "MedSlot Platform"),
        "APP_VERSION": getattr(settings, "APP_VERSION", "1.0.0"),
        "APP_ENV": getattr(settings, "APP_ENV", "dev"),
    }
