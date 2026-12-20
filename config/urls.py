from django.contrib import admin
from django.urls import include, path

from apps.accounts import views as account_views

from . import pwa

urlpatterns = [
    path("", account_views.home, name="home"),
    path("", include("apps.accounts.urls")),
    path("", include("apps.lots.urls")),
    path("", include("apps.summaries.urls")),
    path("", include("apps.certificates.urls")),
    path("manifest.webmanifest", pwa.manifest, name="manifest"),
    path("sw.js", pwa.service_worker, name="service_worker"),
    path("hors-ligne/", pwa.offline, name="offline"),
    path("admin/", admin.site.urls),
]
