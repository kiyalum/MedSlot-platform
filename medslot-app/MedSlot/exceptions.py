from middleware import request_id_ctx
from rest_framework.views import exception_handler


def api_exception_handler(exc, context):
    response = exception_handler(exc, context)
    request = context.get("request")
    corr_id = getattr(request, "request_id", None) or request_id_ctx.get()

    if response is not None:
        response.data = {
            "error": {
                "code": getattr(exc, "default_code", "error"),
                "message": response.data,
                "correlation_id": corr_id,
            }
        }
    return response
