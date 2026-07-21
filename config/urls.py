from django.contrib import admin
from django.urls import include, path
from django.views.generic import TemplateView

from accounts.views import health_check


urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("healthz/", health_check, name="health_check"),
    path("", TemplateView.as_view(template_name="home.html"), name="home"),
]

