"""Bilan du trimestre (F-13) et chiffres du tableau de bord.

Calculé à la demande sur les lots Collecté : aucune saisie supplémentaire.
Poids retenu : poids réel si la Remise est confirmée, sinon poids estimé.
Les tonnes sont arrondies au centième (B-04) : un mois de 46 kg affiche 0,05 t et non 0,0 t.
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.db.models import Count
from django.utils import timezone

from apps.lots.models import Lot, LotStatus

MONTHS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
          "novembre", "décembre"]  # fmt: skip


@dataclass
class MonthLine:
    label: str
    weight_kg: Decimal
    lot_count: int

    @property
    def tonnes(self) -> Decimal:
        return (self.weight_kg / 1000).quantize(Decimal("0.01"))


@dataclass
class QuarterlySummary:
    year: int
    quarter: int
    months: list
    lot_count: int
    avoided_waste_kg: Decimal

    @property
    def label(self) -> str:
        return f"T{self.quarter} {self.year}"

    @property
    def tonnes(self) -> Decimal:
        return (self.avoided_waste_kg / 1000).quantize(Decimal("0.01"))

    @property
    def max_month_kg(self) -> Decimal:
        return max((m.weight_kg for m in self.months), default=Decimal(0)) or Decimal(1)


def quarter_of(day: date) -> tuple[int, int]:
    return day.year, (day.month - 1) // 3 + 1


def _aware(day: date) -> datetime:
    return timezone.make_aware(datetime.combine(day, time.min))


def quarterly_summary(year: int, quarter: int) -> QuarterlySummary:
    first_month = 3 * (quarter - 1) + 1
    months = []
    total = Decimal(0)
    count = 0
    for offset in range(3):
        month = first_month + offset
        start = _aware(date(year, month, 1))
        end = _aware(date(year + (month == 12), month % 12 + 1, 1))
        lots = (
            Lot.objects.filter(
                status=LotStatus.COLLECTED,
                reservations__collected_at__gte=start,
                reservations__collected_at__lt=end,
            )
            .select_related("handover")
            .distinct()
        )
        weight = sum((lot.retained_weight_kg for lot in lots), Decimal(0))
        months.append(MonthLine(MONTHS[month - 1].capitalize(), weight, len(lots)))
        total += weight
        count += len(lots)
    return QuarterlySummary(year, quarter, months, count, total)


def today_counts() -> list:
    """Lots du jour (créneau de retrait aujourd'hui), par statut."""
    today = timezone.localdate()
    rows = (
        Lot.objects.filter(
            pickup_slot_start__gte=_aware(today), pickup_slot_start__lt=_aware(today + timedelta(days=1))
        )
        .values("status")
        .annotate(n=Count("pk"))
    )
    counts = {row["status"]: row["n"] for row in rows}
    return [(value, label, counts.get(value, 0)) for value, label in LotStatus.choices]
