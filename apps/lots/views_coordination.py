"""Parcours Coordination : suivre tous les lots (F-09, écran 22). Consultation seule."""

from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import render

from apps.accounts.models import Merchant, Profile
from apps.accounts.permissions import profile_required

from .models import Lot, LotStatus

PAGE_SIZE = 25


@profile_required(Profile.COORDINATION)
def all_lots(request):
    Lot.objects.expire_past_slots()
    lots = Lot.objects.select_related("merchant", "handover").with_active_reservation().order_by("-created_at")
    status = request.GET.get("statut", "")
    commune = request.GET.get("commune", "")
    query = request.GET.get("q", "").strip()
    active = []
    if status in LotStatus.values:
        lots = lots.filter(status=status)
        active.append(f"statut {LotStatus(status).label}")
    if commune:
        lots = lots.filter(merchant__commune=commune)
        active.append(f"commune {commune}")
    if query:
        lots = lots.filter(Q(merchant__name__icontains=query) | Q(description__icontains=query))
        active.append(f"recherche « {query} »")
    page = Paginator(lots, PAGE_SIZE).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)
    return render(
        request,
        "lots/all_lots.html",
        {
            "page": page,
            "statuses": LotStatus.choices,
            "communes": Merchant.objects.order_by("commune").values_list("commune", flat=True).distinct(),
            "status": status,
            "commune": commune,
            "query": query,
            "active_filters": ", ".join(active),
            "querystring": params.urlencode(),
            "nav": "lots",
        },
    )
