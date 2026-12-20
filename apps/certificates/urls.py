from django.urls import path

from . import views

app_name = "certificates"

urlpatterns = [
    path("coordination/attestations/", views.certificate_form, name="form"),
    path("coordination/attestations/emettre/", views.certificate_issue, name="issue"),
    path("coordination/attestations/<int:pk>/pdf/", views.certificate_pdf, name="pdf"),
]
