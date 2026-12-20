"""Fabriques de données pour les tests (aucune dépendance externe)."""

from itertools import count

from .models import Association, Merchant, Profile, Registration, User

PASSWORD = "MotDePasseSolide2026"
_seq = count(1)


def make_user(profile, approved=True, email=None):
    n = next(_seq)
    user = User.objects.create_user(email=email or f"{profile}{n}@exemple.fr", password=PASSWORD, profile=profile)
    if profile != Profile.COORDINATION:
        Registration.objects.create(
            user=user, status=Registration.Status.APPROVED if approved else Registration.Status.PENDING
        )
    return user


def make_merchant(approved=True, name=None, commune="Évry-Courcouronnes", **kwargs):
    user = make_user(Profile.MERCHANT, approved=approved, **kwargs)
    return Merchant.objects.create(
        user=user,
        name=name or f"Commerce {user.pk}",
        address="1 rue de la Gare",
        commune=commune,
        contact_name="Camille",
    )


def make_association(approved=True, fridge=False, name=None, **kwargs):
    user = make_user(Profile.ASSOCIATION, approved=approved, **kwargs)
    return Association.objects.create(
        user=user,
        name=name or f"Association {user.pk}",
        commune="Corbeil-Essonnes",
        contact_name="Gérard",
        has_refrigerated_vehicle=fridge,
    )


def make_coordination():
    return make_user(Profile.COORDINATION)
