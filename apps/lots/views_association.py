"""Parcours Association : consulter (F-06), réserver (F-07), collecter (F-08), annuler (F-14)."""

from django.contrib import messages
from django.db.models import F, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.accounts.models import Profile
from apps.accounts.permissions import profile_required

from . import services
from .models import Lot, LotStatus

SORTS = {
    "urgence": ("Urgence", [F("use_by_date").asc(nulls_last=True), "best_before_date", "pickup_slot_end"]),
    "commune": ("Commune", ["merchant__commune", "pickup_slot_end"]),
    "poids": ("Poids", ["-estimated_weight_kg"]),
}


@profile_required(Profile.ASSOCIATION)
def available_lots(request):
    """F-06 Consulter les lots disponibles (écran 13)."""
    Lot.objects.expire_past_slots()
    association = request.user.association
    sort = request.GET.get("tri", "urgence")
    if sort not in SORTS:
        sort = "urgence"
    label, ordering = SORTS[sort]
    lots = services.visible_lots_for(association).order_by(*ordering)
    return render(
        request,
        "lots/available.html",
        {
            "lots": lots,
            "sorts": [(key, value[0]) for key, value in SORTS.items()],
            "sort": sort,
            "sort_label": label,
            "hidden_count": services.hidden_cold_lots_count(association),
            "nav": "available",
        },
    )


def _lot_for_association(request, pk):
    """Un lot visible pour l'association : disponible pour elle, ou réservé par elle (même annulé ensuite)."""
    association = request.user.association
    visible = services.visible_lots_for(association).values("pk")
    # La sous-requête évite les doublons de jointure quand l'association a réservé le lot plusieurs fois.
    candidates = Lot.objects.filter(Q(pk__in=visible) | Q(reservations__association=association), pk=pk).values("pk")
    return get_object_or_404(Lot.objects.select_related("merchant").with_active_reservation(), pk__in=candidates)


@profile_required(Profile.ASSOCIATION)
def association_lot_detail(request, pk):
    """Détail d'un lot, en trois états : Déclaré, Réservé par vous, Collecté (écran 15)."""
    Lot.objects.expire_past_slots()
    lot = _lot_for_association(request, pk)
    reservation = lot.active_reservation
    mine = reservation is not None and reservation.association_id == request.user.association.pk
    return render(
        request,
        "lots/association_detail.html",
        {"lot": lot, "reservation": reservation if mine else None, "nav": "available"},
    )


@require_POST
@profile_required(Profile.ASSOCIATION)
def reserve(request, pk):
    try:
        services.reserve_lot(request.user.association, pk)
    except services.LotAlreadyTaken:
        # Écran 14 : la seconde association de la figure 4.
        return render(request, "lots/already_reserved.html", {"nav": "available"}, status=409)
    except Lot.DoesNotExist:
        return render(request, "lots/already_reserved.html", {"nav": "available"}, status=404)
    except services.ReservationError as error:
        messages.error(request, str(error))
        return redirect("lots:available")
    messages.success(
        request,
        "Lot réservé. Collectez-le pendant le créneau de retrait : ensuite, il passera en Non collecté.",
    )
    return redirect("lots:association_detail", pk=pk)


@require_POST
@profile_required(Profile.ASSOCIATION)
def collect(request, pk):
    try:
        services.confirm_collection(request.user.association, pk)
    except (services.ReservationError, Lot.DoesNotExist) as error:
        messages.error(request, str(error) or "Lot introuvable.")
        return redirect("lots:my_reservations")
    messages.success(request, "Collecte confirmée. Le commerce peut maintenant confirmer la remise.")
    return redirect("lots:association_detail", pk=pk)


@profile_required(Profile.ASSOCIATION)
def cancel(request, pk):
    """F-14 : confirmation, puis annulation (écran 16)."""
    lot = _lot_for_association(request, pk)
    if request.method == "POST":
        try:
            services.cancel_reservation(request.user.association, pk)
        except services.ReservationError as error:
            messages.error(request, str(error))
            return redirect("lots:my_reservations")
        messages.success(request, "Réservation annulée. Le lot est de nouveau disponible pour les autres associations.")
        return redirect("lots:my_reservations")
    return render(request, "lots/cancel.html", {"lot": lot, "nav": "reservations"})


@profile_required(Profile.ASSOCIATION)
def my_reservations(request):
    """Mes réservations (écrans 17 et 18), point d'entrée de F-08 et F-14."""
    Lot.objects.expire_past_slots()
    association = request.user.association
    reservations = (
        association.reservations.filter(cancelled_at__isnull=True)
        .select_related("lot", "lot__merchant")
        .order_by("collected_at", "-reserved_at")
    )
    to_collect = [r for r in reservations if r.lot.status == LotStatus.RESERVED]
    # B-01 : l'historique se lit du plus récent au plus ancien, comme Mes lots et le suivi de la Coordination.
    # Un lot Non collecté n'a pas de date de collecte : on le place à la fin de son créneau.
    history = sorted(
        (r for r in reservations if r.lot.status != LotStatus.RESERVED),
        key=lambda r: r.collected_at or r.lot.pickup_slot_end,
        reverse=True,
    )[:30]
    return render(
        request,
        "lots/my_reservations.html",
        {"to_collect": to_collect, "history": history, "nav": "reservations"},
    )
