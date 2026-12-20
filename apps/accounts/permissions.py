"""Contrôle d'accès par profil (F-02, RG : chaque vue vérifie le profil côté serveur)."""

from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect


def profile_required(*profiles):
    """Réserve une vue aux utilisateurs connectés, validés, et dont le profil est autorisé.

    - non connecté : redirection vers la connexion ;
    - inscription En attente ou Refusée : redirection vers la page de statut ;
    - mauvais profil : 403, même si l'adresse a été saisie à la main.
    """

    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            user = request.user
            if not user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            if not user.is_approved:
                return redirect("accounts:status")
            if profiles and user.profile not in profiles:
                raise PermissionDenied
            return view(request, *args, **kwargs)

        return wrapper

    return decorator
