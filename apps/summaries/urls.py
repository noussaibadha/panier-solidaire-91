from django.urls import path

from . import views

app_name = "summaries"

urlpatterns = [
    path("coordination/", views.dashboard, name="dashboard"),
]
