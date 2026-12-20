from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("connexion/", views.LoginView.as_view(), name="login"),
    path("deconnexion/", auth_views.LogoutView.as_view(), name="logout"),
    path("statut/", views.account_status, name="status"),
    path("mon-compte/", views.account, name="account"),
    path("inscription/", views.signup_choose_profile, name="signup"),
    path("inscription/<str:profile>/", views.signup_form, name="signup_form"),
    path("inscription-enregistree/", views.signup_done, name="signup_done"),
    path("coordination/inscriptions/", views.registration_list, name="registrations"),
    path("coordination/inscriptions/<int:pk>/valider/", views.registration_approve, name="registration_approve"),
    path("coordination/inscriptions/<int:pk>/refuser/", views.registration_reject, name="registration_reject"),
]
