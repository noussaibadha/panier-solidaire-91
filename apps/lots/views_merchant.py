"""Parcours Commerce : déclarer (F-04), redéclarer (F-12), suivre ses lots (F-05)."""

from datetime import date
from decimal import Decimal

from django.contrib import messages
from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from apps.accounts.models import Profile
from apps.accounts.permissions import profile_required

from . import services
from .forms import STEPS, HandoverForm
from .models import Lot, LotStatus
from .slots import slot_from_key

DRAFT_KEY = "lot_draft"
PAGE_SIZE = 20
STATUS_FILTERS = [("", "Tous")] + list(LotStatus.choices)


def _serialise(cleaned: dict) -> dict:
    return {k: (str(v) if isinstance(v, (Decimal, date)) else v) for k, v in cleaned.items()}


def _last_lot(merchant):
    return merchant.lots.order_by("-created_at").first()


@profile_required(Profile.MERCHANT)
def declare_step(request, step):
    """Une étape de la déclaration. Le brouillon est gardé en session : revenir en arrière ne perd rien."""
    if step not in (1, 2, 3):
        raise Http404
    draft = request.session.get(DRAFT_KEY, {})
    if step > 1 and not draft.get("step1"):
        return redirect("lots:declare", step=1)
    if step > 2 and not draft.get("step2"):
        return redirect("lots:declare", step=2)

    number, title, form_class = STEPS[step - 1]
    extra = {"last_day": _last_pickup_day(draft)} if step == 3 else {}
    form = form_class(request.POST or None, initial=draft.get(f"step{step}"), **extra)
    if request.method == "POST" and form.is_valid():
        draft[f"step{step}"] = _serialise(form.cleaned_data)
        request.session[DRAFT_KEY] = draft
        if step < 3:
            return redirect("lots:declare", step=step + 1)
        return _create_lot(request, draft)

    last = _last_lot(request.user.merchant) if step == 1 and not draft else None
    storage = (draft.get("step1") or {}).get("storage")
    return render(
        request,
        "lots/declare.html",
        {
            "form": form,
            "step": number,
            "step_title": title,
            "last_lot": last,
            "cold_selected": storage in ("fresh", "frozen"),
            "nav": "declare",
        },
    )


def _last_pickup_day(draft):
    """B-08 : avec une DLC, le retrait doit avoir lieu au plus tard le jour de la DLC."""
    step2 = draft.get("step2") or {}
    if step2.get("date_type") == "use_by" and step2.get("date_limit"):
        return date.fromisoformat(step2["date_limit"])
    return None


def _create_lot(request, draft):
    step1, step2, step3 = draft["step1"], draft["step2"], draft["step3"]
    slot = slot_from_key(step3["pickup_slot"], last_day=_last_pickup_day(draft))
    if slot is None:  # le créneau s'est terminé entre l'affichage et la validation
        messages.error(request, "Ce créneau de retrait n'est plus disponible. Choisissez-en un autre.")
        return redirect("lots:declare", step=3)
    start, end, _label = slot
    is_use_by = step2["date_type"] == "use_by"
    lot = Lot.objects.create(
        merchant=request.user.merchant,
        nature=step1["nature"],
        storage=step1["storage"],
        quantity=int(step1["quantity"]),
        estimated_weight_kg=Decimal(step1["estimated_weight_kg"]),
        description=step1.get("description", ""),
        declared_value=Decimal(step2["declared_value"]),
        use_by_date=step2["date_limit"] if is_use_by else None,
        best_before_date=None if is_use_by else step2["date_limit"],
        pickup_slot_start=start,
        pickup_slot_end=end,
    )
    request.session.pop(DRAFT_KEY, None)
    messages.success(request, "Lot déclaré. Il est maintenant visible des associations.")
    return redirect("lots:merchant_detail", pk=lot.pk)


@profile_required(Profile.MERCHANT)
def declare_cancel(request):
    request.session.pop(DRAFT_KEY, None)
    return redirect("lots:my_lots")


@profile_required(Profile.MERCHANT)
def redeclare(request):
    """F-12 : préremplit la déclaration avec le dernier lot, sauf la date limite et le créneau."""
    last = _last_lot(request.user.merchant)
    if last is None:
        return redirect("lots:declare", step=1)
    request.session[DRAFT_KEY] = {
        "step1": {
            "nature": last.nature,
            "storage": last.storage,
            "quantity": last.quantity,
            "estimated_weight_kg": str(last.estimated_weight_kg),
            "description": last.description,
        },
        "step2": {
            "declared_value": str(last.declared_value),
            "date_type": "use_by" if last.use_by_date else "best_before",
        },
    }
    return redirect("lots:declare", step=2)


@profile_required(Profile.MERCHANT)
def my_lots(request):
    """F-05 Suivre mes lots (écrans 09 et 10)."""
    Lot.objects.expire_past_slots()
    merchant = request.user.merchant
    lots = merchant.lots.all()
    current = request.GET.get("statut", "")
    if current in LotStatus.values:
        lots = lots.filter(status=current)
    else:
        current = ""
    page = Paginator(_with_active_reservation(lots), PAGE_SIZE).get_page(request.GET.get("page"))
    return render(
        request,
        "lots/my_lots.html",
        {
            "lots": page,
            "page": page,
            "filters": STATUS_FILTERS,
            "current": current,
            "current_label": dict(STATUS_FILTERS)[current],
            "last_lot": _last_lot(merchant),
            "nav": "my_lots",
        },
    )


def _with_active_reservation(lots):
    """Précharge la réservation active : le commerce voit quelle association a réservé (F-05, critère 3)."""
    return lots.with_active_reservation()


@profile_required(Profile.MERCHANT)
def merchant_lot_detail(request, pk):
    """Détail d'un lot du commerce (écran 11). Un autre commerce reçoit un 404."""
    Lot.objects.expire_past_slots()
    lot = get_object_or_404(Lot.objects.with_active_reservation(), pk=pk, merchant=request.user.merchant)
    return render(request, "lots/merchant_detail.html", {"lot": lot, "back": reverse("lots:my_lots"), "nav": "my_lots"})


@profile_required(Profile.MERCHANT)
def confirm_handover(request, pk):
    """F-11 Confirmer la remise (écran 12), préremplie avec les valeurs déclarées."""
    lot = get_object_or_404(Lot, pk=pk, merchant=request.user.merchant)
    if lot.status != LotStatus.COLLECTED or hasattr(lot, "handover"):
        messages.error(request, "La remise ne peut être confirmée qu'une fois, sur un lot Collecté.")
        return redirect("lots:merchant_detail", pk=pk)
    form = HandoverForm(
        request.POST or None,
        initial={"actual_weight_kg": lot.estimated_weight_kg, "confirmed_value": lot.declared_value},
    )
    if request.method == "POST" and form.is_valid():
        try:
            services.confirm_handover(request.user.merchant, pk, **form.cleaned_data)
        except services.ReservationError as error:
            messages.error(request, str(error))
        else:
            messages.success(request, "Remise confirmée. Ces valeurs serviront à votre attestation de don.")
        return redirect("lots:merchant_detail", pk=pk)
    return render(request, "lots/handover.html", {"lot": lot, "form": form, "nav": "my_lots"})
