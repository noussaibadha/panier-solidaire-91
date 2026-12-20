from django.contrib import admin
from django.urls import include, path

from apps.accounts import views as account_views

urlpatterns = [
    path("", account_views.home, name="home"),
    path("", include("apps.accounts.urls")),
    path("", include("apps.lots.urls")),
    path("", include("apps.summaries.urls")),
    path("", include("apps.certificates.urls")),
    path("admin/", admin.site.urls),
]
