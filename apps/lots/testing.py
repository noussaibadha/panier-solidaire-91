"""Fabrique de lots pour les tests."""

from datetime import timedelta
from decimal import Decimal

from django.utils import timezone

from .models import Lot


def make_lot(merchant, storage="ambient", status="declared", start_in_hours=2, duration_hours=2, **fields):
    now = timezone.now()
    start = now + timedelta(hours=start_in_hours)
    values = {
        "nature": "bread",
        "quantity": 20,
        "estimated_weight_kg": Decimal("8.0"),
        "declared_value": Decimal("24.00"),
        "use_by_date": timezone.localdate() + timedelta(days=1),
        "pickup_slot_start": start,
        "pickup_slot_end": start + timedelta(hours=duration_hours),
    }
    values.update(fields)
    return Lot.objects.create(merchant=merchant, storage=storage, status=status, **values)
