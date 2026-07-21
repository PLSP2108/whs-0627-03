from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path
from django.views.generic import TemplateView

from accounts.views import health_check


urlpatterns = [
    path("accounts/", include("accounts.urls")),
    path("products/", include("products.urls")),
    path("chat/", include("chat.urls")),
    path("reports/", include("moderation.urls")),
    path("wallet/", include("wallet.urls")),
    path("manage/", include("administration.urls")),
    path("healthz/", health_check, name="health_check"),
    path("", TemplateView.as_view(template_name="home.html"), name="home"),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
