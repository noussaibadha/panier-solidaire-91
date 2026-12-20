from .models import Registration


def coordination(request):
    """Nombre d'inscriptions En attente, affiché dans le menu de la Coordination."""
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated or not user.is_coordination:
        return {}
    return {"pending_count": Registration.objects.filter(status=Registration.Status.PENDING).count()}
