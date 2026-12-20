"""Calcul et émission des attestations de don (F-10, RG-07, RG-08)."""

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.lots.models import Lot, LotStatus

from .models import DonationCertificate


@dataclass
class CertificatePreview:
    merchant: object
    period_start: date
    period_end: date
    lines: list = field(default_factory=list)

    @property
    def lot_count(self) -> int:
        return len(self.lines)

    @property
    def total_weight_kg(self) -> Decimal:
        return sum((Decimal(line["weight_kg"]) for line in self.lines), Decimal(0))

    @property
    def total_value(self) -> Decimal:
        return sum((Decimal(line["value"]) for line in self.lines), Decimal(0))

    @property
    def lots_without_handover(self) -> int:
        return sum(1 for line in self.lines if not line["handover"])


def _bounds(start: date, end: date):
    return (
        timezone.make_aware(datetime.combine(start, time.min)),
        timezone.make_aware(datetime.combine(end + timedelta(days=1), time.min)),
    )


def build_preview(merchant, period_start: date, period_end: date) -> CertificatePreview:
    """Lots Collecté du commerce dont la collecte tombe dans la période (bornes incluses)."""
    start, end = _bounds(period_start, period_end)
    lots = (
        Lot.objects.filter(
            merchant=merchant,
            status=LotStatus.COLLECTED,
            reservations__collected_at__gte=start,
            reservations__collected_at__lt=end,
        )
        .select_related("handover")
        .prefetch_related("reservations")
        .distinct()
        .order_by("pk")
    )
    lines = []
    for lot in lots:
        collected_at = next(r.collected_at for r in lot.reservations.all() if r.collected_at)
        lines.append(
            {
                "lot_id": lot.pk,
                "collected_on": timezone.localtime(collected_at).date().isoformat(),
                "nature": lot.get_nature_display(),
                "weight_kg": str(lot.retained_weight_kg),
                "value": str(lot.retained_value),
                "handover": hasattr(lot, "handover"),
            }
        )
    lines.sort(key=lambda line: (line["collected_on"], line["lot_id"]))
    return CertificatePreview(merchant, period_start, period_end, lines)


@transaction.atomic
def issue_certificate(preview: CertificatePreview, issued_by) -> DonationCertificate:
    """Fige les totaux et les lignes : une correction ultérieure d'un lot ne change pas l'attestation."""
    if not preview.lines:
        raise ValueError("Aucun lot collecté sur cette période : pas d'attestation.")
    return DonationCertificate.objects.create(
        merchant=preview.merchant,
        period_start=preview.period_start,
        period_end=preview.period_end,
        lot_count=preview.lot_count,
        total_weight_kg=preview.total_weight_kg,
        total_value=preview.total_value,
        lots_without_handover=preview.lots_without_handover,
        lines=preview.lines,
        issued_by=issued_by,
    )
