"""Générer une attestation de don (F-10, écran 23)."""

from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.text import slugify
from django.views.decorators.http import require_POST

from apps.accounts.models import Profile
from apps.accounts.permissions import profile_required

from .forms import CertificateForm
from .models import DonationCertificate
from .pdf import render_certificate
from .services import build_preview, issue_certificate


@profile_required(Profile.COORDINATION)
def certificate_form(request):
    """Paramètres et aperçu. L'aperçu ne crée rien : seule l'émission fige l'attestation."""
    form = CertificateForm(request.GET or None)
    preview = None
    if form.is_bound and form.is_valid():
        preview = build_preview(
            form.cleaned_data["merchant"], form.cleaned_data["period_start"], form.cleaned_data["period_end"]
        )
    return render(
        request,
        "certificates/form.html",
        {
            "form": form,
            "preview": preview,
            "issued": DonationCertificate.objects.select_related("merchant")[:10],
            "nav": "certificates",
        },
    )


@require_POST
@profile_required(Profile.COORDINATION)
def certificate_issue(request):
    form = CertificateForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Paramètres de l'attestation invalides.")
        return redirect("certificates:form")
    preview = build_preview(
        form.cleaned_data["merchant"], form.cleaned_data["period_start"], form.cleaned_data["period_end"]
    )
    if not preview.lines:
        messages.error(request, "Aucun lot collecté sur cette période : aucune attestation n'est générée.")
        return redirect("certificates:form")
    certificate = issue_certificate(preview, issued_by=request.user)
    return redirect("certificates:pdf", pk=certificate.pk)


@profile_required(Profile.COORDINATION)
def certificate_pdf(request, pk):
    certificate = get_object_or_404(DonationCertificate.objects.select_related("merchant"), pk=pk)
    response = HttpResponse(render_certificate(certificate), content_type="application/pdf")
    period = f"{certificate.period_start:%Y%m%d}-{certificate.period_end:%Y%m%d}"
    filename = f"attestation-{slugify(certificate.merchant.name)}-{period}.pdf"
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response
