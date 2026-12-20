from django.conf import settings

from .models import Registration


def network(request):
    """Territoire et ville de signature, lus dans la configuration."""
    return {"territory": settings.NETWORK_TERRITORY, "signature_city": settings.NETWORK_SIGNATURE_CITY}


def coordination(request):
    """Nombre d'inscriptions En attente, affiché dans le menu de la Coordination."""
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated or not user.is_coordination:
        return {}
    return {"pending_count": Registration.objects.filter(status=Registration.Status.PENDING).count()}
