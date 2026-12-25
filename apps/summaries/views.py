from django.shortcuts import render
from django.utils import timezone

from apps.accounts.models import Profile
from apps.accounts.permissions import profile_required
from apps.lots.models import Lot

from .services import quarter_of, quarterly_summary, today_counts


@profile_required(Profile.COORDINATION)
def dashboard(request):
    """Tableau de bord de la Coordination (écran 20) : lots du jour et bilan du trimestre (F-13)."""
    Lot.objects.expire_past_slots()
    current = quarter_of(timezone.localdate())
    year, quarter = current
    try:
        year = int(request.GET.get("annee", year))
        quarter = int(request.GET.get("trimestre", quarter))
    except ValueError:
        pass
    # B-05 : un trimestre futur n'a pas encore de bilan ; on revient au trimestre en cours.
    if quarter not in (1, 2, 3, 4) or year < 2020 or (year, quarter) > current:
        year, quarter = current
    previous = (year - 1, 4) if quarter == 1 else (year, quarter - 1)
    following = None if (year, quarter) == current else ((year + 1, 1) if quarter == 4 else (year, quarter + 1))
    return render(
        request,
        "summaries/dashboard.html",
        {
            "today": today_counts(),
            "summary": quarterly_summary(year, quarter),
            "previous": previous,
            "following": following,
            "nav": "dashboard",
        },
    )
