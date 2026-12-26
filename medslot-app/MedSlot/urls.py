"""
URL configuration for MedSlot project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""

from django.conf.urls.i18n import set_language
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.shortcuts import render
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView


def custom_403(request, exception=None):
    return render(request, "errors/403.html", {"request_path": request.path}, status=403)


def custom_404(request, exception=None):
    return render(request, "errors/404.html", {"request_path": request.path}, status=404)


def custom_500(request):
    return render(request, "errors/500.html", status=500)


urlpatterns = [
    path("admin/", admin.site.urls),
    path("i18n/setlang/", set_language, name="set_language"),
    path("accounts/login/", auth_views.LoginView.as_view(template_name="registration/login.html"), name="login"),
    path("accounts/logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("api/v1/webhooks/", include(("apps.webhooks.urls", "webhooks"), namespace="webhooks")),
    path("api/v1/bookings/", include(("apps.bookings.urls", "bookings"), namespace="bookings")),
    path("api/v1/catalog/", include(("apps.catalog.urls", "catalog"), namespace="catalog")),
]

handler403 = custom_403
handler404 = custom_404
handler500 = custom_500
