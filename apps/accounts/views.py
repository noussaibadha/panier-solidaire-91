from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import AssociationSignupForm, LoginForm, MerchantSignupForm, RejectRegistrationForm
from .models import Profile, Registration
from .permissions import profile_required

SIGNUP_FORMS = {
    Profile.MERCHANT: MerchantSignupForm,
    Profile.ASSOCIATION: AssociationSignupForm,
}


class LoginView(auth_views.LoginView):
    """F-02 Se connecter (écrans 01 et 02)."""

    form_class = LoginForm
    template_name = "accounts/login.html"
    redirect_authenticated_user = True


def home(request):
    """Aiguille chaque profil vers son écran d'accueil."""
    user = request.user
    if not user.is_authenticated:
        return redirect("accounts:login")
    if not user.is_approved:
        return redirect("accounts:status")
    if user.is_coordination:
        return redirect("accounts:registrations")
    if user.is_merchant:
        return redirect("lots:my_lots")
    # L'écran d'accueil de l'Association arrive en IT-3.
    return render(request, "accounts/home_placeholder.html")


@login_required
def account_status(request):
    """Écrans 03 et 04 : compte En attente ou Refusé, sans accès aux écrans métier."""
    if request.user.is_approved:
        return redirect("home")
    registration = getattr(request.user, "registration", None)
    return render(request, "accounts/status.html", {"registration": registration})


def signup_choose_profile(request):
    """F-01, étape 1 sur 2 : choix du profil (écran 05)."""
    if request.user.is_authenticated:
        return redirect("home")
    return render(request, "accounts/signup_profile.html")


def signup_form(request, profile):
    """F-01, étape 2 sur 2 : formulaire propre au profil."""
    if request.user.is_authenticated:
        return redirect("home")
    form_class = SIGNUP_FORMS.get(profile)
    if form_class is None:
        raise Http404
    form = form_class(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("accounts:signup_done")
    return render(
        request,
        "accounts/signup_form.html",
        {"form": form, "profile_label": Profile(profile).label},
    )


def signup_done(request):
    """Écran 06 : inscription transmise à la Coordination."""
    return render(request, "accounts/signup_done.html")


@profile_required(Profile.COORDINATION)
def registration_list(request):
    """F-03 : inscriptions En attente, par profil (écran 21)."""
    pending = Registration.objects.filter(status=Registration.Status.PENDING).select_related(
        "user", "user__merchant", "user__association"
    )
    processed = (
        Registration.objects.exclude(status=Registration.Status.PENDING)
        .select_related("user", "user__merchant", "user__association")
        .order_by("-decided_at")[:20]
    )
    return render(
        request,
        "accounts/registration_list.html",
        {
            "pending_merchants": [r for r in pending if r.user.profile == Profile.MERCHANT],
            "pending_associations": [r for r in pending if r.user.profile == Profile.ASSOCIATION],
            "processed": processed,
            "nav": "registrations",
        },
    )


@require_POST
@profile_required(Profile.COORDINATION)
def registration_approve(request, pk):
    registration = get_object_or_404(Registration, pk=pk, status=Registration.Status.PENDING)
    registration.approve(by=request.user)
    messages.success(request, f"Inscription de {registration.organisation_name} validée.")
    return redirect("accounts:registrations")


@profile_required(Profile.COORDINATION)
def registration_reject(request, pk):
    """Refus avec motif obligatoire et confirmation (F-03, critères 3 et 5)."""
    registration = get_object_or_404(Registration, pk=pk, status=Registration.Status.PENDING)
    form = RejectRegistrationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        registration.reject(by=request.user, reason=form.cleaned_data["reason"])
        messages.success(request, f"Inscription de {registration.organisation_name} refusée.")
        return redirect("accounts:registrations")
    return render(
        request,
        "accounts/registration_reject.html",
        {"registration": registration, "form": form, "nav": "registrations"},
    )


@profile_required(Profile.MERCHANT, Profile.ASSOCIATION)
def account(request):
    """Écran 19 : Mon compte."""
    user = request.user
    organisation = user.merchant if user.is_merchant else user.association
    return render(request, "accounts/account.html", {"organisation": organisation, "nav": "account"})
